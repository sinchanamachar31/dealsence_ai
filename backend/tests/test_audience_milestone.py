
"""Focused end-to-end authorization and preservation checks using disposable files."""
from contextlib import closing
import sqlite3
from pathlib import Path
import secrets

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError

from backend.database.audience_runtime import AudienceRuntime, sqlite_engine
from backend.database.audience_schema import AudienceSchema, install_sqlite_username_guards
from backend.main import app
from backend.scripts.migrate_creator_roster import migrate_roster
from backend.scripts.migrate_creator_identity import migrate_identity
from backend.scripts.prepare_audience_demo import provision_creator, seed

ROOT = Path(__file__).resolve().parents[2]
ORIGIN = "http://127.0.0.1:3304"
HEADERS = {"Origin": ORIGIN, "X-DealSense-Intent": "account-action"}
PASSWORD = "test-only-credentials"


@pytest.fixture(scope="module")
def roster(tmp_path_factory):
    folder = tmp_path_factory.mktemp("audience-roster")
    paths = [folder / name for name in ("dealsense_sim.db", "dealsense_core.db")]
    for target in paths:
        with (closing(sqlite3.connect((ROOT / target.name).as_uri() + "?mode=ro&immutable=1", uri=True)) as src,
              closing(sqlite3.connect(target)) as dst):
            src.backup(dst)
    migrate_roster(*paths)
    migrate_identity(*paths)
    return paths[0]


@pytest.fixture
def runtime(roster, tmp_path, monkeypatch):
    target = tmp_path / "simulation.sqlite"
    with (closing(sqlite3.connect(roster.as_uri() + "?mode=ro&immutable=1", uri=True)) as src,
          closing(sqlite3.connect(target)) as dst):
        src.backup(dst)
    engine = sqlite_engine(target)
    tables = AudienceSchema()
    with engine.begin() as connection:
        tables.metadata.create_all(connection, tables=tables.tables)
        install_sqlite_username_guards(connection)
    runtime = AudienceRuntime(engine, secrets.token_bytes(32), [ORIGIN], loopback_http=True)
    monkeypatch.setattr(app.state, "audience_runtime", runtime, raising=False)
    yield runtime
    engine.dispose()


@pytest.fixture
def client(runtime):
    instance = TestClient(app, base_url=ORIGIN, headers=HEADERS)
    yield instance
    instance.close()


def register(client, platform="social", name="native.tester", role="audience"):
    result = client.post(f"/api/accounts/{platform}/register",
                         json={"username": name, "password": PASSWORD, "role": role})
    assert result.status_code == 201, result.text
    return result


def login(client, platform, name):
    result = client.post(f"/api/accounts/{platform}/login", json={"username": name, "password": PASSWORD})
    assert result.status_code == 200, result.text
    return {"X-CSRF-Token": result.json()["csrf"]}


def test_auth_rotation_reuse_logout_and_platform_separation(client, runtime):
    oversized = "test-invalid-" + "x" * 140
    rejected = client.post("/api/accounts/social/login", json={"username": "native.tester", "password": oversized})
    assert rejected.status_code == 422 and oversized not in rejected.text
    registration = register(client)
    assert all("HttpOnly" in header and "SameSite=strict" in header for header in registration.headers.get_list("set-cookie"))
    assert registration.json().keys() == {"id", "username", "role", "csrf"}
    schema = runtime.schema
    with runtime.transaction() as db:
        verifier = db.scalar(select(schema.credentials["social"].c.verifier))
        stored = db.scalar(select(schema.sessions["social"].c.refresh_digest))
    assert verifier.startswith("$argon2id$") and PASSWORD not in verifier
    initial = client.cookies.get("ds_local_social_refresh")
    assert initial != stored and len(stored) == 64
    assert client.get("/api/accounts/social/session").status_code == 200
    client.cookies.set("ds_local_core_access", client.cookies.get("ds_local_social_access"))
    assert client.get("/api/accounts/core/session").status_code == 401
    assert client.post("/api/accounts/social/refresh").status_code == 403
    proof = {"X-CSRF-Token": registration.json()["csrf"]}
    assert client.post("/api/accounts/social/refresh", headers={**proof, "Origin": "https://untrusted.invalid"}).status_code == 403
    assert client.post("/api/accounts/social/refresh", headers=proof).status_code == 200
    current = client.cookies.get("ds_local_social_refresh")
    assert initial != current
    with closing(TestClient(app, base_url=ORIGIN, headers=HEADERS)) as replay:
        replay.cookies.set("ds_local_social_refresh", initial)
        assert replay.post("/api/accounts/social/refresh", headers=proof).status_code == 401
    assert client.get("/api/accounts/social/session").status_code == 401
    headers = login(client, "social", "native.tester")
    assert client.post("/api/accounts/social/logout", headers=headers).status_code == 200
    assert client.get("/api/accounts/social/session").status_code == 401


def test_namespace_and_idempotent_fictional_audience(client, runtime):
    assert seed(runtime) == seed(runtime) == 1000
    with runtime.transaction() as db:
        table = runtime.schema.personas
        rows = db.execute(select(table)).mappings().all()
        assert len({row["account_id"] for row in rows}) == 1000
        assert len({tuple(row["preferences"]["interests"]) for row in rows}) > 50
        existing = db.scalar(select(runtime.schema.legacy_claims.c.username_key))
        seeded_actor = rows[0]["account_id"]
    with pytest.raises(IntegrityError):
        with runtime.transaction(write=True) as db:
            db.execute(runtime.schema.claims.update().where(runtime.schema.claims.c.account_id == seeded_actor)
                       .values(username_key=existing))
    assert client.post("/api/accounts/social/register", json={
        "username": existing, "password": PASSWORD, "role": "audience"
    }).status_code == 409
    assert client.post("/api/accounts/social/register", json={
        "username": "self.assigned", "password": PASSWORD, "role": "creator"
    }).status_code == 403
    register(client)
    assert client.post("/api/accounts/social/register", json={
        "username": "@NATIVE.TESTER", "password": PASSWORD, "role": "audience"
    }).status_code == 409


def test_link_checks_profile_session_role_expiry_and_replay(client, runtime):
    social_user = provision_creator(runtime, 3, PASSWORD)
    social = login(client, "social", social_user)
    result = register(client, "core", "core.creator", "creator")
    core = {"X-CSRF-Token": result.json()["csrf"]}
    start = "/api/accounts/link/start"
    confirm = "/api/accounts/link/confirm"
    assert client.post(start, headers=core, json={"creator_id": 2, "password": PASSWORD}).status_code == 403
    assert client.post(start, headers=core, json={"creator_id": 3, "password": "wrong"}).status_code == 403
    payload = {"creator_id": 3, "password": PASSWORD}
    token = client.post(start, headers=core, json=payload).json()["challenge"]
    with runtime.transaction(write=True) as db:
        table = runtime.schema.challenges
        db.execute(table.update().values(expires_at=0))
    assert client.post(confirm, headers=social, json={"challenge": token}).status_code == 403
    token = client.post(start, headers=core, json=payload).json()["challenge"]
    assert client.post(confirm, headers=core, json={"challenge": token}).status_code == 403
    with closing(TestClient(app, base_url=ORIGIN, headers=HEADERS)) as stranger:
        other = register(stranger, "core", "other.creator", "creator")
        peer = login(stranger, "social", social_user)
        assert stranger.post(confirm, headers=peer, json={"challenge": token}).status_code == 403
        assert stranger.get("/api/accounts/core/creator-links").json() == []
        assert other.json()["id"] != result.json()["id"]
    response = client.post(confirm, headers=social, json={"challenge": token})
    assert response.status_code == 201 and response.json()["monitoring"] is False
    assert client.post(confirm, headers=social, json={"challenge": token}).status_code == 403
    assert client.get("/api/accounts/core/creator-links").json() == [
        {"creator_id": 3, "handle": "@rey.roomtorep", "monitoring": False}
    ]
    assert client.post("/api/internal/comments/sync").status_code == 501


def test_cross_site_authorization_allow_deny_repeat_and_revoke(client, runtime):
    social_user = provision_creator(runtime, 3, PASSWORD)
    social = login(client, "social", social_user)
    result = register(client, "core", "oauth.creator", "creator")
    core = {"X-CSRF-Token": result.json()["csrf"]}

    started = client.post("/api/oauth/authorization/start", headers=core)
    assert started.status_code == 201
    state = started.json()["state"]
    details = client.get("/api/oauth/authorization", params={"state": state}, headers=social)
    assert details.status_code == 200
    assert details.json()["creator_id"] == 3
    decision = client.post("/api/oauth/authorization/decision", headers=social,
                           json={"state": state, "approve": True})
    assert decision.status_code == 200
    mismatched = client.post("/api/oauth/token", headers=core,
                             json={"state": "x" * 43, "code": decision.json()["code"]})
    assert mismatched.status_code == 403
    exchanged = client.post("/api/oauth/token", headers=core,
                            json={"state": state, "code": decision.json()["code"]})
    assert exchanged.status_code == 201
    assert exchanged.json()["creator_id"] == 3
    assert client.post("/api/oauth/token", headers=core,
                       json={"state": state, "code": decision.json()["code"]}).status_code == 403

    links = client.get("/api/accounts/core/creator-links", headers=core).json()
    assert len(links) == 1 and links[0]["creator_id"] == 3

    repeat = client.post("/api/oauth/authorization/start", headers=core).json()
    client.get("/api/oauth/authorization", params={"state": repeat["state"]}, headers=social)
    repeated_decision = client.post("/api/oauth/authorization/decision", headers=social,
                                    json={"state": repeat["state"], "approve": True}).json()
    repeated = client.post("/api/oauth/token", headers=core,
                            json={"state": repeat["state"], "code": repeated_decision["code"]})
    assert repeated.status_code == 201
    assert repeated.json()["link_id"] == exchanged.json()["link_id"]
    assert len(client.get("/api/accounts/core/creator-links", headers=core).json()) == 1

    denied_user = provision_creator(runtime, 2, PASSWORD)
    denied_social = login(client, "social", denied_user)
    denied = client.post("/api/oauth/authorization/start", headers=core).json()
    denied_result = client.post("/api/oauth/authorization/decision", headers=denied_social,
                                json={"state": denied["state"], "approve": False})
    assert denied_result.status_code == 200
    assert denied_result.json()["decision"] == "denied"
    assert denied_result.json()["code"] is None

    revoked = client.post("/api/oauth/revoke", headers=core, json={"creator_id": 3})
    assert revoked.status_code == 200 and revoked.json()["revoked"] is True
    assert client.get("/api/accounts/core/creator-links", headers=core).json() == []
    assert client.post("/api/oauth/revoke", headers=core, json={"creator_id": 3}).status_code == 404


def test_cross_site_authorization_rejects_expired_code(client, runtime):
    social_user = provision_creator(runtime, 2, PASSWORD)
    social = login(client, "social", social_user)
    result = register(client, "core", "expired.oauth.creator", "creator")
    core = {"X-CSRF-Token": result.json()["csrf"]}
    started = client.post("/api/oauth/authorization/start", headers=core).json()
    client.get("/api/oauth/authorization", params={"state": started["state"]}, headers=social)
    decision = client.post("/api/oauth/authorization/decision", headers=social,
                           json={"state": started["state"], "approve": True}).json()
    with runtime.transaction(write=True) as db:
        db.execute(runtime.schema.authorizations.update().values(created_at=0, expires_at=1))
    assert client.post("/api/oauth/token", headers=core,
                       json={"state": started["state"], "code": decision["code"]}).status_code == 403


def test_exact_ten_creator_identity_and_content_records(client):
    expected = {
        1: ("@mayaspoonful", "Maya Narayanan", "ananya.nourish@example.com"),
        2: ("@kiara.in.daylight", "Kiara Sethi", "meera.glowlab@example.com"),
        3: ("@rey.roomtorep", "Reyansh Malhotra", "rohan.movewell@example.com"),
        4: ("@vihaan.oneport", "Vihaan Kapoor", "kabir.desksetup@example.com"),
        5: ("@ishani.keeps", "Ishani Hegde", "tara.earthhome@example.com"),
        6: ("@ritvikt", "Ritvik Talwar", "community.food01@example.com"),
        25: ("@ahanluthra", "Ahan Luthra", "community.beauty01@example.com"),
        44: ("@samaira.rep", "Samaira Chitale", "community.fitness01@example.com"),
        63: ("@meenal.blocks", "Meenal Tiwari", "community.tech01@example.com"),
        82: ("@eshankohli", "Eshan Kohli", "community.home01@example.com"),
    }
    for creator_id, (handle, name, email) in expected.items():
        profile = client.get("/api/sim/creators/" + handle)
        assert profile.status_code == 200
        data = profile.json()
        assert (data["id"], data["handle"], data["display_name"], data["niche"]) == (
            creator_id, handle, name, data["niche"])
        assert data["contents"]
        assert "login_email" not in data
        with client.app.state.audience_runtime.transaction() as db:
            stored = db.execute(text(
                "SELECT login_email FROM sim_creators WHERE id=:creator_id"
            ), {"creator_id": creator_id}).scalar_one()
        assert stored == email


def test_complete_creator_directory_preserves_inactive_records(client):
    active = client.get("/api/sim/creators?limit=200").json()
    complete = client.get("/api/sim/creators?limit=200&include_inactive=true").json()
    assert len(active) == 100
    assert len(complete) == 120
    assert len({row["id"] for row in complete}) == 120
    assert sum(row["is_active"] is False for row in complete) == 20


def test_social_state_replies_ownership_counts_and_history(client, runtime):
    with runtime.transaction() as db:
        history = db.execute(text("SELECT * FROM sim_comments ORDER BY id")).all()
        imported_likes = db.scalar(text("SELECT likes FROM sim_content WHERE id=24"))
        archived = db.scalar(text("SELECT id FROM sim_creators WHERE NOT is_active LIMIT 1"))
    headers = {"X-CSRF-Token": register(client).json()["csrf"]}
    path = "/api/community/content/24"
    create = client.post(path + "/comments", headers=headers, json={"text": "Warm-up question"})
    assert create.status_code == 201, create.text
    parent = create.json()["id"]
    reply = client.post(path + "/comments", headers=headers, json={"text": "A reply", "parent_id": parent})
    assert reply.status_code == 201
    assert client.post("/api/community/content/1/comments", headers=headers,
                       json={"text": "Wrong post", "parent_id": parent}).status_code == 422
    for action in ("like", "save"):
        for active in (True, True, False, False, True):
            assert client.put(path + "/" + action, headers=headers, json={"active": active}).status_code == 200
    for active in (True, True, False, False, True):
        followed = client.put("/api/community/creators/3/follow", headers=headers, json={"active": active}).json()
        assert followed["observed"] == int(active)
    assert client.put(f"/api/community/creators/{archived}/follow", headers=headers, json={"active": True}).status_code == 404
    with closing(TestClient(app, base_url=ORIGIN, headers=HEADERS)) as other:
        other_headers = {"X-CSRF-Token": register(other, name="another.user").json()["csrf"]}
        assert other.patch(path + "/comments/" + parent, headers=other_headers, json={"text": "Unauthorized edit"}).status_code == 403
        assert other.delete(path + "/comments/" + parent, headers=other_headers).status_code == 403
    assert client.patch(path + "/comments/" + parent, headers=headers, json={"text": "Edited"}).status_code == 200
    with closing(TestClient(app, base_url=ORIGIN, headers=HEADERS)) as reloaded:
        reloaded.cookies.update(client.cookies)
        state = reloaded.get(path + "?include_comments=true").json()
        assert state["liked"] and state["saved"] and state["observed_likes"] == 1 and state["observed_comments"] == 2
        assert any(row["text"] == "Edited" and row["owned"] for row in state["comments"])
    assert client.delete(path + "/comments/" + parent, headers=headers).status_code == 200
    state = client.get(path + "?include_comments=true").json()
    assert state["observed_comments"] == 1
    assert any(row["id"] == parent and row["deleted"] and row["text"] is None for row in state["comments"])
    with runtime.transaction() as db:
        assert db.execute(text("SELECT * FROM sim_comments ORDER BY id")).all() == history
        assert db.scalar(text("SELECT likes FROM sim_content WHERE id=24")) == imported_likes
        assert db.scalar(select(func.count()).select_from(runtime.schema.outbox)) == 13
        assert db.scalar(select(func.count()).select_from(runtime.schema.revisions)) == 4


def test_secure_cookie_configuration(runtime):
    secure = AudienceRuntime(runtime.engine, secrets.token_bytes(32), ["https://dealsense.example"])
    assert not secure.loopback_http
    with pytest.raises(ValueError):
        AudienceRuntime(runtime.engine, secrets.token_bytes(32), ["http://other.example"], loopback_http=True)
    with pytest.raises(ValueError):
        AudienceRuntime(runtime.engine, secrets.token_bytes(32), ["http://127.0.0.1:3304"])


def test_direct_foreign_key_constraints(runtime):
    with pytest.raises(IntegrityError):
        with runtime.transaction(write=True) as db:
            db.execute(runtime.schema.likes.insert().values(account_id="missing", content_id=24, created_at=1))
