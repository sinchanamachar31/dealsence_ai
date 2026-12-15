
"""Focused consent, durable queues and read-gate tests on isolated stores."""
from contextlib import closing
from pathlib import Path
import secrets
import sqlite3

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import func, select
from starlette.requests import Request

from backend.api import audience_social, monitoring_routes
from backend.core.config import settings
from backend.database.audience_runtime import AudienceRuntime, sqlite_engine
from backend.database.audience_schema import install_sqlite_username_guards
from backend.main import app
from backend.scripts.monitoring_dev import upgrade
from backend.scripts.prepare_audience_demo import provision_creator
from backend.services import audience_auth as auth, monitoring as gate, observation_worker as worker
from backend.tests.test_audience_milestone import HEADERS, ORIGIN, PASSWORD, login, register, roster


@pytest.fixture
def clock(monkeypatch):
    time = [auth.now()]
    monkeypatch.setattr(auth, "now", lambda: time[0])
    monkeypatch.setattr(gate, "now", lambda: time[0])
    monkeypatch.setattr(worker, "now", lambda: time[0])
    return time


@pytest.fixture
def runtime(tmp_path, roster, monkeypatch, clock):
    target = tmp_path / "sim.sqlite"
    with (closing(sqlite3.connect(roster.as_uri() + "?mode=ro&immutable=1", uri=True)) as source,
          closing(sqlite3.connect(target)) as destination):
        source.backup(destination)
    engine = sqlite_engine(target)
    runtime = AudienceRuntime(engine, secrets.token_bytes(32), [ORIGIN], loopback_http=True)
    with engine.begin() as db:
        runtime.schema.metadata.create_all(db, tables=runtime.schema.tables)
        install_sqlite_username_guards(db)
    upgrade(runtime)
    runtime.monitoring_ready = True
    monkeypatch.setattr(app.state, "audience_runtime", runtime, raising=False)
    yield runtime
    engine.dispose()


@pytest.fixture
def clients(runtime):
    for creator in (2, 3):
        provision_creator(runtime, creator, PASSWORD)
    with (closing(TestClient(app, base_url=ORIGIN, headers=HEADERS)) as owner,
          closing(TestClient(app, base_url=ORIGIN, headers=HEADERS)) as other,
          closing(TestClient(app, base_url=ORIGIN, headers=HEADERS, raise_server_exceptions=False)) as audience):
        handles = ("rey.roomtorep", "kiara.in.daylight")
        actors = []
        for creator, handle, client in zip((3, 2), handles, (owner, other)):
            social = login(client, "social", handle)
            core = {"X-CSRF-Token": register(client, "core", handle, "creator").json()["csrf"]}
            request = client.post("/api/accounts/link/start", headers=core,
                                  json={"creator_id": creator, "password": PASSWORD})
            assert request.status_code == 201, request.text
            confirm = client.post("/api/accounts/link/confirm", headers=social,
                                 json={"challenge": request.json()["challenge"]})
            assert confirm.status_code == 201 and confirm.json()["monitoring"] is False
            snapshot = client.get("/api/monitoring/core").json()[0]
            assert snapshot["grants"] == [] and snapshot["requests"] == []
            link = snapshot["id"]
            social_link = client.get("/api/monitoring/social").json()[0]
            assert social_link["id"] == link and social_link["requester_username"] == handle
            actors.append((client, link, core, social))
        audience_headers = {"X-CSRF-Token": register(audience).json()["csrf"]}
        yield *actors, (audience, audience_headers)


def request(owner, days=0, scopes=gate.READ_SCOPES):
    client, link, headers, _ = owner
    response = client.post(f"/api/monitoring/core/links/{link}/requests", headers=headers,
                           json={"scopes": sorted(scopes), "history_days": days})
    assert response.status_code == 201, response.text
    return response.json()["request_id"]


def decision(owner, request_id, *, days=0, approve=True):
    client, link, _, headers = owner
    return client.post(f"/api/monitoring/social/links/{link}/requests/{request_id}/decision",
                       headers=headers, json={"approve": approve, "history_days": days})


def grant(owner, clock, *, days=0, scopes=gate.READ_SCOPES):
    created = decision(owner, request(owner, days, scopes), days=days)
    assert created.status_code == 200, created.text
    clock[0] += 1
    return created.json()["grant_id"]


def revoke(owner, grant_id):
    client, link, _, social = owner
    return client.post(f"/api/monitoring/social/links/{link}/grants/{grant_id}/revoke", headers=social)


def comment(audience, body, content_id=24):
    client, headers = audience
    result = client.post(f"/api/community/content/{content_id}/comments", headers=headers, json={"text": body})
    assert result.status_code == 201, result.text
    return result.json()["id"]


def evidence(owner, grant_id):
    return owner[0].get(f"/api/monitoring/core/grants/{grant_id}/observations")


def count(runtime, table):
    with runtime.transaction() as db:
        return db.scalar(select(func.count()).select_from(table))


def test_consent_ownership_scopes_rejection_and_expiration(runtime, clients, clock):
    owner, other, audience = clients
    schema = runtime.monitoring
    comment(audience, "Pre-linking-authority data")
    worker.tick(runtime, schema)
    assert count(runtime, schema.observations) == 0
    assert count(runtime, schema.receipts) == 1
    bad_scopes = owner[0].post(f"/api/monitoring/core/links/{owner[1]}/requests", headers=owner[2],
        json={"scopes": sorted(gate.READ_SCOPES | {"audience.public.read"}), "history_days": 0})
    assert bad_scopes.status_code == 422
    item = request(owner, 7)
    denied = other[0].post(f"/api/monitoring/social/links/{owner[1]}/requests/{item}/decision", headers=other[3],
                          json={"approve": True, "history_days": 7})
    assert denied.status_code == 404
    assert decision(owner, item).status_code == 422
    assert decision(owner, item, approve=False).json()["approved"] is False
    pending = request(owner)
    clock[0] += gate.REQUEST_TTL
    assert decision(owner, pending).status_code == 409
    history = owner[0].get("/api/monitoring/core").json()[0]["requests"]
    assert next(item["status"] for item in history if item["id"] == pending) == "expired"
    live = grant(owner, clock)
    path = f"/api/monitoring/core/grants/{live}/observations"
    assert other[0].get(path).status_code == 404
    assert owner[0].post("/api/accounts/social/logout", headers=owner[3]).status_code == 200
    assert evidence(owner, live).status_code == 200
    clock[0] += 1
    with runtime.transaction(write=True) as db:
        db.execute(schema.grants.update().where(schema.grants.c.id == live).values(ends_at=clock[0]))
    assert evidence(owner, live).status_code == 404
    worker.sweep(runtime, schema)
    assert owner[0].get("/api/monitoring/core").json()[0]["grants"][0]["status"] == "expired"
    assert owner[0].post("/api/internal/comments/sync").status_code == 501


def test_history_exact_boundaries_and_provenance(runtime, clients, clock):
    owner, _, _ = clients
    schema = runtime.monitoring
    now = clock[0]
    with runtime.transaction() as db:
        legacy = db.execute(select(schema.legacy.c.id, schema.legacy.c.created_at)
                            .where(schema.legacy.c.content_id == 24).limit(3)).all()
    assert len(legacy) == 3
    from datetime import datetime, timezone
    with runtime.transaction(write=True) as db:
        for (cid, _), value in zip(legacy, (now-7*gate.DAY-1, now-7*gate.DAY, now)):
            db.execute(schema.legacy.update().where(schema.legacy.c.id == cid)
                       .values(created_at=datetime.fromtimestamp(value, timezone.utc).replace(tzinfo=None)))
    live = grant(owner, clock, days=7, scopes=gate.SCOPES)
    worker.tick(runtime, schema)
    rows = evidence(owner, live).json()
    assert {item["comment_key"] for item in rows} == {f"legacy:{legacy[1][0]}"}
    assert rows[0]["provenance"] == "legacy_unverified" and rows[0]["author_id"] is None


def test_atomicity_edits_deletes_and_revocation_fencing(runtime, clients, clock, monkeypatch):
    owner, other, audience = clients
    schema = runtime.monitoring
    cid = grant(owner, clock)
    unaffected = grant(other, clock)
    client, headers = audience
    real_log_event = audience_social.log_event
    def abort(*args, **kwargs):
        real_log_event(*args, **kwargs)
        raise RuntimeError("rollback fixture")
    with monkeypatch.context() as context:
        context.setattr(audience_social, "log_event", abort)
        assert client.post("/api/community/content/24/comments", headers=headers, json={"text": "rollback"}).status_code == 500
    assert count(runtime, schema.source.outbox) == count(runtime, schema.source.comments) == 0
    item = comment(audience, "Unicode ಚಹಾ — chai ☕")
    comment(audience, "Independently authorized comment", 13)
    worker.tick(runtime, schema)
    worker.tick(runtime, schema)
    first = evidence(owner, cid).json()
    assert len(first) == 1 and first[0]["body"] == "Unicode ಚಹಾ — chai ☕" and first[0]["author_id"] is None
    edit_path = f"/api/community/content/24/comments/{item}"
    assert client.patch(edit_path, headers=headers, json={"text":"new revision"}).status_code == 200
    assert evidence(owner, cid).json() == []
    worker.dispatch(runtime,schema)
    lease = worker.claim(runtime, schema)
    assert worker.begin_work(runtime,schema,lease)
    assert revoke(owner,cid).status_code == 200
    assert not worker.finish(runtime,schema,lease,True)
    assert evidence(owner,cid).status_code == 404
    assert count(runtime,schema.observations) == 2
    assert [row["body"] for row in evidence(other, unaffected).json()] == ["Independently authorized comment"]
    with runtime.transaction() as db:
        assert db.scalar(select(schema.observations.c.body).where(schema.observations.c.grant_id == cid)) is None
    assert client.delete(edit_path, headers=headers).status_code == 200
    worker.tick(runtime,schema)
    new_grant=grant(owner,clock)
    worker.tick(runtime,schema)
    assert evidence(owner,new_grant).json() == []


def test_restart_duplicates_revisions_retry_and_replay(runtime, clients, clock):
    owner, other, audience = clients
    schema = runtime.monitoring
    live = grant(owner, clock, scopes=gate.SCOPES)
    comment(audience,"restart and replay")
    worker.dispatch(runtime,schema)
    worker.dispatch(runtime,schema)
    assert count(runtime,schema.jobs) == 1
    stale = worker.claim(runtime,schema)
    assert worker.begin_work(runtime,schema,stale)
    clock[0] += worker.LEASE
    current = worker.claim(runtime,schema)
    assert current["epoch"] == stale["epoch"] + 1
    assert not worker.finish(runtime,schema,stale,True)
    while current["attempts"] < worker.ATTEMPTS:
        worker.retry(runtime,schema,current)
        assert worker.claim(runtime,schema) is None
        clock[0] += 512
        current = worker.claim(runtime,schema)
    worker.retry(runtime,schema,current)
    assert worker.claim(runtime,schema) is None
    listing = f"/api/monitoring/core/links/{owner[1]}/failed-jobs"
    assert [job["id"] for job in owner[0].get(listing).json()] == [current["id"]]
    assert other[0].get(listing).status_code == 404
    failed = f"/api/monitoring/core/links/{owner[1]}/jobs/{current['id']}/replay"
    assert other[0].post(failed,headers=other[2]).status_code == 404
    assert owner[0].post(failed,headers=owner[2]).status_code == 200
    worker.tick(runtime,schema)
    rows=evidence(owner,live).json()
    assert len(rows)==1 and rows[0]["author_id"]
    cid=rows[0]["comment_key"]
    client,headers=audience
    path=f"/api/community/content/24/comments/{cid}"
    assert client.patch(path,headers=headers,json={"text":"second"}).status_code==200
    assert client.patch(path,headers=headers,json={"text":"third"}).status_code==200
    worker.tick(runtime,schema)
    assert [x["body"] for x in evidence(owner,live).json()]==["third"]
    assert client.delete(path,headers=headers).status_code==200
    assert evidence(owner,live).json()==[]
    worker.tick(runtime,schema)
    assert evidence(owner,live).json()==[]


def test_notification_cursor_is_recipient_bound(runtime, clients, clock):
    owner, other, _ = clients
    def headers(client):
        content = "; ".join(f"{key}={value}" for key,value in client.cookies.items())
        return Request({"type":"http","headers":[(b"cookie",content.encode())]})
    schema=runtime.monitoring
    with closing(TestClient(app,base_url=ORIGIN,headers=HEADERS)) as anonymous:
        assert anonymous.get("/api/monitoring/core/events").status_code==401
        preflight = anonymous.options("/api/monitoring/core/events", headers={"Origin": settings.cors_origins[0],
            "Access-Control-Request-Method": "GET", "Access-Control-Request-Headers": "last-event-id"})
        assert preflight.status_code == 200 and "Last-Event-ID" in preflight.headers["access-control-allow-headers"]
    first=monitoring_routes.notification_batch(runtime,headers(owner[0]),None)
    assert first[1] is None and "event: reset" in first[2][0]
    request(owner)
    owned=monitoring_routes.notification_batch(runtime,headers(owner[0]),None)
    assert owned[1] and "event: reset" in owned[2][0]
    foreign=monitoring_routes.notification_batch(runtime,headers(other[0]),owned[1])
    assert foreign[1] is None and "event: reset" in foreign[2][0] and owned[1] not in foreign[2][0]
    with runtime.transaction(write=True) as db:
        gate.note(db,schema,owned[0])
    resumed=monitoring_routes.notification_batch(runtime,headers(owner[0]),owned[1])
    assert len(resumed[2])==1 and "event: update" in resumed[2][0] and resumed[1]!=owned[1]
