from contextlib import closing
from dataclasses import replace
from pathlib import Path
import sqlite3

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from backend.database.creator_roster import reviewed_roster
from backend.database.sim_db import get_sim_db
from backend.main import app
from backend.models.sim_models import SimContent, SimCreator
from backend.scripts.migrate_creator_roster import migrate_roster, validate_roster
from backend.services.instagram_ai_bridge import (
    _visible_candidate_ids,
    _visible_synthetic_creators,
    adapt_creator_for_ai,
    prepare_enriched_product,
    load_instagram_creators,
    resolve_instagram_creator,
)
from backend.services.simulation_feed import diversified_content_ids


ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def snapshots(tmp_path):
    paths = tuple(tmp_path / p for p in ("dealsense_sim.db", "dealsense_core.db"))
    for path in paths:
        with (
            closing(sqlite3.connect((ROOT / path.name).as_uri() + "?mode=ro&immutable=1", uri=True)) as source,
            closing(sqlite3.connect(path)) as target,
        ):
            source.backup(target)
    return paths


@pytest.fixture
def migrated(snapshots):
    result = migrate_roster(*snapshots)
    assert result["handles_corrected"] == 115
    assert result["before"] == result["after"]
    return snapshots


def test_roster_preserves_ids_content_comments_core_and_is_idempotent(snapshots):
    sim, core = snapshots
    rows = reviewed_roster()
    target = rows[5]
    with closing(sqlite3.connect(core)) as db:
        db.execute("""
            INSERT INTO creator_promotion_listings
            (sim_creator_id,creator_handle,creator_name,niche,followers,engagement_rate,total_comments_tracked,
             high_intent_comments,audience_demand_score,promotion_fit_score,recommended_fee,available_for_promo,promotion_status)
            VALUES (?,?,?,?,1,0,0,0,0,0,0,1,'available')
        """, (target.creator_id, target.old_username, target.full_name, target.niche))
        db.commit()
    first = migrate_roster(sim, core)
    assert first["before"] == first["after"]
    assert first["before"]["sim_content"]["rows"] == 349
    assert first["before"]["sim_comments"]["rows"] == 938
    second = migrate_roster(sim, core)
    assert second["already_applied"] and second["rows_written"] == 0
    with closing(sqlite3.connect(core)) as db:
        assert db.execute("SELECT creator_handle FROM creator_promotion_listings").fetchone() == (target.new_username,)
    with closing(sqlite3.connect(sim)) as db:
        assert db.execute("SELECT id FROM sim_creators WHERE NOT is_active ORDER BY id").fetchall() == [
            (row.creator_id,) for row in rows if not row.is_active
        ]
        assert db.execute("SELECT count(DISTINCT lower(handle)) FROM sim_creators").fetchone() == (120,)
        assert db.execute("SELECT id,handle FROM sim_creators WHERE is_demo_creator AND is_active ORDER BY spotlight_order").fetchall() == [
            (row.creator_id, row.old_username) for row in sorted(
                (row for row in rows if row.is_demo), key=lambda row: row.spotlight_order
            )
        ]


@pytest.mark.parametrize("replacement", ["@bad handle", "@MEERA.GLOWLAB"])
def test_roster_rejects_invalid_and_colliding_handles(replacement):
    items = list(reviewed_roster())
    items[5] = replace(items[5], new_username=replacement)
    with pytest.raises(ValueError, match="invalid|collision"):
        validate_roster(tuple(items))


def test_roster_rejects_unreviewed_identity_without_partial_migration(snapshots):
    with closing(sqlite3.connect(snapshots[0])) as db:
        db.execute("UPDATE sim_creators SET niche='Different' WHERE id=101")
        db.commit()
    with pytest.raises(ValueError, match="reviewed cohort"):
        migrate_roster(*snapshots)
    with closing(sqlite3.connect(snapshots[0])) as db:
        assert "is_active" not in {row[1] for row in db.execute("PRAGMA table_info(sim_creators)")}
        assert db.execute("SELECT handle FROM sim_creators WHERE id=100").fetchone() == ("@community.home19",)


@pytest.fixture
def con(migrated):
    engine = create_engine("sqlite:///" + migrated[0].as_posix())
    try:
        yield engine
    finally:
        engine.dispose()


@pytest.fixture
def client(con):
    def override():
        with Session(con) as db:
            yield db
    app.dependency_overrides[get_sim_db] = override
    try:
        http = TestClient(app)
        try:
            yield http
        finally:
            http.close()
    finally:
        app.dependency_overrides.pop(get_sim_db, None)


def test_active_directory_spotlight_stats_and_aliases(client):
    rows = client.get("/api/sim/creators").json()
    assert len(rows) == 100 and all(row["is_active"] and not row["handle"].startswith("@community.") for row in rows)
    spot = client.get("/api/sim/spotlight").json()
    assert [row["handle"] for row in spot] == [
        "@meera.glowlab", "@kabir.desksetup", "@ananya.nourish", "@tara.earthhome", "@rohan.movewell",
    ]
    counts = client.get("/api/sim/stats").json()
    assert (counts["active_creators"], counts["inactive_creators"], counts["total_creators"]) == (100, 20, 120)
    old = client.get("/api/sim/creators/@community.home19")
    assert old.status_code == 200 and old.json()["id"] == 100
    assert client.get("/api/sim/creators/" + old.json()["handle"]).json()["id"] == 100
    assert client.get("/api/sim/creators/@community.fashion19").status_code == 404


def test_feed_pages_equal_whole_feed_and_preserve_all_active_content(client):
    def get(limit, offset=0):
        return client.get("/api/sim/feed", params={"demo_only": False, "limit": limit, "offset": offset}).json()

    full = get(500)
    ids = [item["id"] for item in full]
    assert len(ids) == len(set(ids)) == 280
    assert all(item["creator"]["is_active"] and item["creator_id"] <= 100 for item in full)
    assert all(a["creator_id"] != b["creator_id"] for a, b in zip(full[:30], full[1:30]))
    pages = [item["id"] for start in range(0, 280, 37) for item in get(37, start)]
    assert pages == ids



def test_read_only_feed_window_and_direct_post(client, con):
    params = {"demo_only": False, "limit": 12, "include_window": True}
    first = client.get("/api/sim/feed", params=params).json()
    assert len(first["items"]) == 12 and first["has_more"] and first["next_offset"] == 12
    full = client.get("/api/sim/feed", params={"demo_only": False, "limit": 500}).json()
    assert first["through_id"] == max(item["id"] for item in full)
    second = client.get("/api/sim/feed", params={
        **params, "through_id": first["through_id"], "offset": first["next_offset"],
    }).json()
    assert first["items"] + second["items"] == full[:24]
    item = first["items"][0]
    assert client.get("/api/sim/content/" + item["content_slug"]).json() == item
    with Session(con) as db:
        archived_slug = db.query(SimContent.content_slug).join(SimCreator).filter(SimCreator.is_active.is_(False)).first()[0]
    assert client.get("/api/sim/content/" + archived_slug).status_code == 404
    videos = client.get("/api/sim/feed", params={**params, "videos": True}).json()
    assert videos["items"] and all(row["video_path"] for row in videos["items"])
    assert client.get("/api/sim/content/no-such-post").status_code == 404


def test_diversification_handles_empty_and_uneven_populations():
    assert list(diversified_content_ids([])) == []
    assert list(diversified_content_ids([(4, 7), (3, 7), (2, 8), (1, 7)])) == [4, 2, 3, 1]
    assert list(diversified_content_ids([(4, 7), (3, 7)])) == [4, 3]


def test_demo_designation_does_not_change_the_ai_match_score(con):
    with Session(con) as db:
        creator = db.get(SimCreator, 2)
        assert creator.is_demo_creator
        spotlight_candidate = adapt_creator_for_ai(creator)
        creator.is_demo_creator = False
        creator.spotlight_order = None
        standard_candidate = adapt_creator_for_ai(creator)
    from ai_engine.recommendation.matching_engine import SmartMatchingEngine

    product, _ = prepare_enriched_product({
        "product_name": "SPF 50 sunscreen", "product_category": "Beauty & Skincare",
        "product_description": "Daily fragrance-free sunblock",
    })
    engine = SmartMatchingEngine(enable_semantic=False)
    results = [
        engine.recommend(product, top_k=1, candidate_source="instagram_backend",
                         external_candidates=[candidate], matching_mode="tfidf")[0]
        for candidate in (spotlight_candidate, standard_candidate)
    ]
    assert results[0]["match_score"] == results[1]["match_score"]


def test_ai_visibility_filters_archived_creators_and_synthetic_aliases(con):
    with Session(con) as db:
        candidates = load_instagram_creators(db)
        assert len(candidates) == 100
        assert resolve_instagram_creator(db, "ig_sim_101") is None
        assert resolve_instagram_creator(db, "@community.home19").id == 100
        inactive = db.get(SimCreator, 101)
        synthetics = [
            {"influencer_id": "syn_current", "instagram_handle": inactive.handle},
            {"influencer_id": "syn_legacy", "instagram_handle": inactive.previous_handle},
            {"influencer_id": "ig_sim_101", "instagram_handle": "@anotherhandle"},
            {"influencer_id": "syn_unrelated", "instagram_handle": "@unrelated"},
        ]
        filtered = _visible_synthetic_creators(db, synthetics)
        assert filtered == synthetics[-1:]
        assert _visible_candidate_ids(
            None, "combined", synthetics, filtered, [{"influencer_id": "ig_sim_2", "external_creator_id": "2"}],
        ) == ["2", "ig_sim_2", "syn_unrelated"]
