"""Focused verification for DS-02D-Lite.2 database-independent media integration."""

from contextlib import closing
import hashlib
import json
from pathlib import Path
import sqlite3
from types import SimpleNamespace

import pytest

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from backend.core.config import settings
from backend.database.creator_media_ds02d import (
    MEDIA_MANIFEST_PATH,
    resolve_content_media_paths,
    resolve_creator_avatar_url,
)
from backend.database.sim_db import get_sim_db
from backend.main import app
from backend.models.sim_models import SimContent
from backend.scripts.migrate_creator_roster import migrate_roster

ROOT = Path(__file__).resolve().parents[2]


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _static_path(url_path: str) -> Path:
    return (settings.static_dir / url_path[len("/static/"):]).resolve()


def test_ds02d_manifest_and_static_assets_match_hashes():
    manifest = json.loads(MEDIA_MANIFEST_PATH.read_text(encoding="utf-8"))
    assert manifest["flagship_avatar_count"] == 5
    assert manifest["community_avatar_count"] == 95
    assert manifest["content_override_count"] == 1

    flagship_expected = {
        "1": "/static/media/avatars/creator_1_mayaspoonful.jpg",
        "2": "/static/media/avatars/creator_2_kiara_in_daylight.jpg",
        "3": "/static/media/avatars/creator_3_rey_roomtorep.jpg",
        "4": "/static/media/avatars/creator_4_vihaan_oneport.jpg",
        "5": "/static/media/avatars/creator_5_ishani_keeps.jpg",
    }
    for cid, expected_url in flagship_expected.items():
        entry = manifest["creator_avatars"][cid]
        assert entry["tier"] == "flagship"
        assert entry["avatar_url"] == expected_url
        disk_file = _static_path(expected_url)
        assert disk_file.is_file()
        assert _sha256(disk_file) == entry["sha256"]

    assert set(manifest["creator_avatars"]) == {str(i) for i in range(1, 101)}
    flagship_urls = set(flagship_expected.values())
    community_urls = set()
    for cid_num in range(6, 101):
        entry = manifest["creator_avatars"][str(cid_num)]
        assert entry["tier"] == "community_shared"
        assert entry["avatar_url"] not in flagship_urls
        assert entry["avatar_url"].startswith("/static/media/avatars/community_")
        community_urls.add(entry["avatar_url"])
        disk_file = _static_path(entry["avatar_url"])
        assert disk_file.is_file()
        assert _sha256(disk_file) == entry["sha256"]

    assert len(community_urls) == 10

    c24 = manifest["content_overrides"]["24"]
    assert c24["thumbnail_path"] == "/static/media/versions/ds02d_lite/content_24_fitness_warmup.jpg"
    assert _static_path(c24["thumbnail_path"]).is_file()
    assert _sha256(_static_path(c24["thumbnail_path"])) == c24["sha256"]
    assert _static_path(c24["original_thumbnail_path"]).is_file()


def test_archived_creators_and_shared_content_keep_boundaries():
    assert resolve_creator_avatar_url(101, None, is_active=False) is None
    assert resolve_creator_avatar_url(2, None, is_active=False) is None
    assert resolve_content_media_paths(
        151, "/static/media/thumbnails/fitness_demo_04_warmup_checklist.jpg", None, is_active=True
    ) == ("/static/media/thumbnails/fitness_demo_04_warmup_checklist.jpg", None)
    assert resolve_content_media_paths(
        24, "/static/media/thumbnails/fitness_demo_04_warmup_checklist.jpg", None, is_active=True
    ) == ("/static/media/versions/ds02d_lite/content_24_fitness_warmup.jpg", None)


@pytest.fixture(scope="module")
def roster_snapshot(tmp_path_factory):
    folder = tmp_path_factory.mktemp("ds02d-roster")
    sim_copy, core_copy = (folder / filename for filename in ("dealsense_sim.db", "dealsense_core.db"))
    for target in (sim_copy, core_copy):
        with (
            closing(sqlite3.connect((ROOT / target.name).as_uri() + "?mode=ro&immutable=1", uri=True)) as src,
            closing(sqlite3.connect(target)) as dst,
        ):
            src.backup(dst)
    migrate_roster(sim_copy, core_copy)
    return sim_copy


@pytest.mark.parametrize("restricted_runtime", [False, True], ids=["sqlite", "restricted-request-path"])
def test_sim_routes_serve_ds02d_media_without_mutating_sqlite(roster_snapshot, monkeypatch, restricted_runtime):
    sim_copy = roster_snapshot
    before_hash = _sha256(sim_copy)

    engine = create_engine("sqlite:///file:" + sim_copy.as_posix() + "?mode=ro&immutable=1&uri=true")
    if restricted_runtime:
        # Exercise the real restricted dependency and middleware against a disposable
        # SQLite store. Live PostgreSQL authentication is outside this test.
        monkeypatch.setattr(app.state, "pg_runtime", SimpleNamespace(social_session=lambda: Session(engine)), raising=False)
    else:
        def sqlite_session():
            with Session(engine) as session:
                yield session

        monkeypatch.setitem(app.dependency_overrides, get_sim_db, sqlite_session)
    try:
        # Keep the app lifespan out of this test so no startup DDL or AI warmup runs.
        client = TestClient(app)
        try:
            spotlight = client.get("/api/sim/spotlight").json()
            assert len(spotlight) == 5
            assert all(row["avatar_url"].startswith("/static/media/avatars/creator_") for row in spotlight)

            creators = client.get("/api/sim/creators").json()
            assert len(creators) == 100
            assert all(row["avatar_url"] and _static_path(row["avatar_url"]).is_file() for row in creators)

            rey = client.get("/api/sim/creators/3").json()
            c24 = next(item for item in rey["contents"] if item["id"] == 24)
            assert c24["thumbnail_path"] == "/static/media/versions/ds02d_lite/content_24_fitness_warmup.jpg"

            post24 = client.get(f"/api/sim/content/{c24['content_slug']}").json()
            assert post24["thumbnail_path"] == "/static/media/versions/ds02d_lite/content_24_fitness_warmup.jpg"
            assert post24["creator"]["avatar_url"] == "/static/media/avatars/creator_3_rey_roomtorep.jpg"

            with Session(engine) as db:
                shared_slug = db.query(SimContent.content_slug).filter(SimContent.id == 151).scalar()
            assert shared_slug
            shared_post = client.get(f"/api/sim/content/{shared_slug}").json()
            assert shared_post["thumbnail_path"] == "/static/media/thumbnails/fitness_demo_04_warmup_checklist.jpg"
            for url in (rey["avatar_url"], post24["thumbnail_path"]):
                asset = client.get(url)
                assert asset.status_code == 200 and asset.headers["content-type"] == "image/jpeg"
            if restricted_runtime:
                assert client.post("/api/sim/auth/login", json={"username": "demo"}).status_code == 501

            reels = client.get("/api/sim/feed", params={"demo_only": True, "videos": True}).json()
            flagship_reels = [r for r in reels if r["creator_id"] <= 5 and r["media_type"] == "reel"]
            assert len(flagship_reels) == 20
            assert all(_static_path(r["video_path"]).is_file() and _static_path(r["thumbnail_path"]).is_file() for r in flagship_reels)
        finally:
            client.close()
    finally:
        engine.dispose()

    assert _sha256(sim_copy) == before_hash
