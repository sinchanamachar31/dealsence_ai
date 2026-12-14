from contextlib import closing
from pathlib import Path
import sqlite3

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from backend.database.creator_identity import approved_identities
from backend.database.creator_roster import reviewed_roster
from backend.database.sim_db import get_sim_db, init_sim_db
from backend.main import app
from backend.scripts import seed_sim_db
from backend.scripts.migrate_creator_identity import migrate_identity, pair_hashes
from backend.scripts.migrate_creator_roster import backup_pair, migrate_roster
from backend.scripts.seed_fashion_creators import seed_fashion_creators
from backend.services.instagram_ai_bridge import _visible_synthetic_creators
from backend.services.username_registry import normalize_username

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def legacy_pair(tmp_path):
    paths = tuple(ROOT / name for name in ("dealsense_sim.db", "dealsense_core.db"))
    backup_pair(*paths, tmp_path / "copy")
    result = tuple(tmp_path / "copy" / p.name for p in paths)
    migrate_roster(*result)
    return result


@pytest.mark.parametrize(("value", "expected"), [
    (" @Kiara.In.Daylight ", "kiara.in.daylight"), ("COMMUNITY.HOME19", "community.home19"),
    ("@@bad", None), ("with space", None), ("a" * 31, None), ("näme", None), ("", None),
])
def test_username_normalization(value, expected):
    assert normalize_username(value) == expected


def test_two_file_rollback_and_core_listing_reconciliation(legacy_pair):
    sim, core = legacy_pair
    with closing(sqlite3.connect(core)) as db, db:
        db.execute("""
            INSERT INTO creator_promotion_listings
            (sim_creator_id,creator_handle,creator_name,niche,followers,engagement_rate,total_comments_tracked,
             high_intent_comments,audience_demand_score,promotion_fit_score,recommended_fee,available_for_promo,promotion_status)
            VALUES (2,'@meera.glowlab','Meera Shah','Clean Skincare & Beauty',123,0.02,5,2,1,0,97,1,'available')
        """)
    before = pair_hashes(*legacy_pair)

    def interrupt():
        raise RuntimeError("injected after core and simulation updates")

    with pytest.raises(RuntimeError, match="injected"):
        migrate_identity(*legacy_pair, after_reconcile=interrupt)
    assert pair_hashes(*legacy_pair) == before
    result = migrate_identity(*legacy_pair)
    assert result["registry_count"] == 355 and result["before"] == result["after"]
    with closing(sqlite3.connect(core)) as db:
        assert db.execute("SELECT creator_handle,creator_name,followers FROM creator_promotion_listings").fetchone() == (
            "@kiara.in.daylight", "Kiara Sethi", 123
        )
    complete = pair_hashes(*legacy_pair)
    assert migrate_identity(*legacy_pair)["rows_written"] == 0
    assert migrate_roster(*legacy_pair)["advanced_identity_version"] == "DS-02B.1C"
    assert pair_hashes(*legacy_pair) == complete


def test_unapproved_bio_is_rejected_before_change(legacy_pair):
    with closing(sqlite3.connect(legacy_pair[0])) as db, db:
        db.execute("UPDATE sim_creators SET bio='Unexpected' WHERE id=74")
    before = pair_hashes(*legacy_pair)
    with pytest.raises(ValueError, match="provenance"):
        migrate_identity(*legacy_pair)
    assert pair_hashes(*legacy_pair) == before


def test_registry_constraints(legacy_pair):
    migrate_identity(*legacy_pair)
    with closing(sqlite3.connect(legacy_pair[0])) as db:
        for sql in (
            "INSERT INTO sim_usernames VALUES ('UPPERCASE', 2, 0, 'fixture')",
            "INSERT OR REPLACE INTO sim_usernames VALUES ('meera.glowlab', 4, 0, 'fixture')",
            "INSERT INTO sim_usernames VALUES ('another_key', 2, 1, 'fixture')",
            "INSERT INTO sim_usernames VALUES ('missing', 999, 0, 'fixture')",
            "UPDATE sim_creators SET handle='@manual_change' WHERE id=2",
            "DELETE FROM sim_usernames WHERE username_key='kiara.in.daylight'",
        ):
            with pytest.raises(sqlite3.IntegrityError):
                db.execute(sql)


def test_profile_aliases_and_archived_candidate_filter(legacy_pair):
    migrate_identity(*legacy_pair)
    engine = create_engine("sqlite:///" + legacy_pair[0].as_posix())

    def session_override():
        with Session(engine) as db:
            yield db

    app.dependency_overrides[get_sim_db] = session_override
    try:
        client = TestClient(app)
        for handle in ("KIARA.IN.DAYLIGHT", "@meera.glowlab", "2", "IG_SIM_2"):
            response = client.get("/api/sim/creators/" + handle)
            assert response.status_code == 200
            assert (response.json()["id"], response.json()["handle"], response.json()["bio"]) == (
                2, "@kiara.in.daylight", approved_identities()[2].bio
            )
        for handle in ("community.food01", "@aarav.kitchennotes", "@ritvikt"):
            assert client.get("/api/sim/creators/" + handle).json()["id"] == 6
        archive = reviewed_roster()[100]
        tokens = (archive.previous_handle, archive.new_username, approved_identities()[101].handle, "ig_sim_101", "101")
        for handle in tokens:
            assert client.get("/api/sim/creators/" + handle).status_code == 404
            assert client.get("/api/instagram/creators/" + handle + "?candidate_source=instagram_backend").status_code == 404
        for handle in ("MEERA.GLOWLAB", "ig_sim_2"):
            ai = client.get("/api/instagram/creators/" + handle + "?candidate_source=instagram_backend").json()
            assert (ai["influencer_id"], ai["instagram_handle"], ai["name"]) == (
                "ig_sim_2", "@kiara.in.daylight", "Kiara Sethi"
            )
        assert [item["id"] for item in client.get("/api/sim/spotlight").json()] == [2, 4, 1, 5, 3]
        with Session(engine) as db:
            probe = [{"influencer_id": "syn_" + str(i), "instagram_handle": h} for i, h in enumerate(tokens[:3])]
            assert not _visible_synthetic_creators(db, probe)
    finally:
        app.dependency_overrides.pop(get_sim_db, None)
        engine.dispose()


def test_fresh_seed_converges_and_leaves_partial_state_unmarked(tmp_path, monkeypatch):
    sim, core = tmp_path / "fresh.db", tmp_path / "core.db"
    source = ROOT / "dealsense_core.db"
    with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as live, closing(sqlite3.connect(core)) as db:
        live.backup(db)
    engine = create_engine("sqlite:///" + sim.as_posix())
    init_sim_db(engine)
    factory = sessionmaker(bind=engine)
    monkeypatch.setattr(seed_sim_db, "SessionLocal", factory)
    seed_sim_db.seed_database()
    with closing(sqlite3.connect(sim)) as db:
        assert db.execute("SELECT count(*) FROM sim_creators").fetchone() == (100,)
        assert db.execute("SELECT count(*) FROM sim_usernames").fetchone() == (295,)
        assert not db.execute("SELECT 1 FROM sqlite_master WHERE name='sim_identity_migrations'").fetchone()
    with pytest.raises(ValueError, match="complete DS-02B roster"):
        migrate_identity(sim, core)
    with factory() as db:
        assert seed_fashion_creators(db, count=10)["added_creators"] == 10
        assert seed_fashion_creators(db)["added_creators"] == 10
        assert seed_fashion_creators(db)["added_creators"] == 0
    seed_sim_db.seed_database()
    assert migrate_identity(sim, core)["registry_count"] == 355
    assert migrate_identity(sim, core)["rows_written"] == 0
    engine.dispose()
