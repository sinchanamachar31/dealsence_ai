from contextlib import contextmanager
import logging
import secrets
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from backend.main import app
from backend.api.studio_routes import profiles
from backend.models.sim_models import SimCreator

ROOT = "/api/instagram/studio"
BRIEF = dict(product_name="Trail watch", description="GPS smartwatch for outdoor fitness",
             category="Technology & Gadgets", budget=50000)
AUTH = {"Authorization": "Bearer fixture-access"}


def test_postgres_projection_compiles_without_private_relations():
    from contextlib import nullcontext
    from unittest.mock import Mock

    db = Mock(no_autoflush=nullcontext())
    db.execute.return_value.mappings.return_value = []
    assert profiles(db) == []
    statement = db.execute.call_args.args[0]
    sql = str(statement.compile(dialect=postgresql.dialect())).lower()
    assert "where sim_creators.is_active is true" in sql
    assert "order by sim_creators.id" in sql
    assert set(statement.selected_columns.keys()) == {
        "id", "handle", "display_name", "bio", "niche", "follower_count",
        "engagement_rate", "audience_age", "audience_gender_distribution", "audience_location",
    }
    assert len(statement.get_final_froms()) == 1


@pytest.fixture
def studio(monkeypatch):
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    SimCreator.__table__.create(engine)
    with Session(engine) as db:
        for key in (421, 809):
            db.add(SimCreator(id=key, handle=f"watch{key}", display_name="Trail reviews",
                              follower_count=22000, engagement_rate=0.043, is_active=key == 421,
                              bio="GPS smartwatch reviews", niche="Technology & Gadgets",
                              login_email=f"private{key}@example.invalid", audience_age={"18-24": 70}))
        db.commit()
        db.connection().exec_driver_sql("PRAGMA query_only=ON")
    queries = []

    @event.listens_for(engine, "before_cursor_execute")
    def record(conn, cursor, statement, params, context, many):
        queries.append(statement.lower())
        assert statement.lstrip().lower().startswith("select")

    @contextmanager
    def social_session():
        with Session(engine) as db:
            yield db

    monkeypatch.setenv("DEALSENSE_STUDIO_READ_TOKEN", "fixture-access")
    monkeypatch.setattr(app.state, "pg_runtime", SimpleNamespace(social_session=social_session), raising=False)
    client = TestClient(app)
    try:
        yield client, queries
    finally:
        client.close()
        engine.dispose()


def test_requires_access_before_query(studio, monkeypatch):
    client, queries = studio
    for headers in ({}, {"Authorization": "Bearer wrong"}):
        assert client.post(ROOT + "/recommend", json=BRIEF, headers=headers).status_code == 401
    monkeypatch.delenv("DEALSENSE_STUDIO_READ_TOKEN")
    assert client.post(ROOT + "/recommend", json=BRIEF, headers=AUTH).status_code == 503
    assert not queries


@pytest.mark.parametrize("case", ["extra", "wrong_type", "malformed", "mounted"])
def test_studio_validation_never_echoes_input(studio, monkeypatch, caplog, case):
    client, queries = studio
    token = secrets.token_urlsafe(32)
    monkeypatch.setenv("DEALSENSE_STUDIO_READ_TOKEN", token)
    caplog.set_level(logging.DEBUG)
    headers = {"Authorization": "Bearer " + token, "Content-Type": "application/json"}
    payload = {"json": {**BRIEF, "token": token}}
    if case == "wrong_type":
        payload = {"json": {**BRIEF, "budget": token}}
    elif case == "malformed":
        payload = {"content": '{"token":"' + token + '",'}
    if case == "mounted":
        mounted = TestClient(app, root_path="/gateway")
        try:
            response = mounted.post("/gateway" + ROOT + "/recommend", headers=headers, **payload)
        finally:
            mounted.close()
    else:
        response = client.post(ROOT + "/recommend", headers=headers, **payload)
    assert response.status_code == 422
    assert response.headers["cache-control"] == "no-store"
    assert response.json() == {"detail": "One or more submitted fields are invalid."}
    assert token not in response.text + str(response.headers) + caplog.text
    assert not queries


def test_studio_auth_responses_keep_token_private(studio, monkeypatch, caplog):
    client, _ = studio
    token = secrets.token_urlsafe(32)
    monkeypatch.setenv("DEALSENSE_STUDIO_READ_TOKEN", token)
    caplog.set_level(logging.DEBUG)
    headers = {"Authorization": "Bearer " + token}
    responses = [
        client.get(ROOT + "/status", headers=headers),
        client.get("/openapi.json"),
        client.post(ROOT + "/recommend", json=BRIEF, headers=headers),
        client.post(ROOT + "/recommend", json=BRIEF, headers={"Authorization": "Bearer " + token + "x"}),
    ]
    monkeypatch.delenv("DEALSENSE_STUDIO_READ_TOKEN")
    responses.append(client.post(ROOT + "/recommend", json=BRIEF, headers=headers))
    assert [r.status_code for r in responses] == [200, 200, 200, 401, 503]
    assert all(token not in r.text + str(r.headers) for r in responses)
    assert token not in caplog.text


def test_read_only_external_ranking(studio):
    client, queries = studio
    status = client.get(ROOT + "/status").json()
    assert status["active_creators"] == 1 and status["evaluation"]["source"] == "ai_assisted"
    response = client.post(ROOT + "/recommend", json=BRIEF, headers=AUTH)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["authorized_demand_evidence"] is False and len(body["results"]) == 1
    item = body["results"][0]
    assert item["external_creator_id"] == "421" and item["instagram_handle"] == "@watch421"
    assert item["matching_mode"] == "hybrid" and item["semantic_similarity"] is not None
    assert item["match_autopsy"]["weighted_contributions"]
    assert item["audience_evidence"] == dict(age=True, gender=False, interests=False, location=False)
    assert "private421" not in response.text
    assert all("login_email" not in q and "sim_comments" not in q and "sim_content" not in q for q in queries)


def test_studio_budget_and_validation(studio):
    client, _ = studio
    def post(**changes):
        return client.post(ROOT + "/recommend", json={**BRIEF, **changes}, headers=AUTH)
    assert post(budget=1, strict_budget=True).json()["results"] == []
    assert post(target_age_range="45-18").status_code == 422
    assert post(candidate_source="synthetic_dataset").status_code == 422
    assert post(description="  ").status_code == 422


def test_no_eligible_profiles_never_selects_synthetic_pool(studio, monkeypatch):
    from backend.api import studio_routes

    client, _ = studio
    monkeypatch.setattr(studio_routes, "profiles", lambda db: [])
    monkeypatch.setattr(studio_routes.bridge, "get_matching_engine",
                        lambda: pytest.fail("Empty source must not rank other creators"))
    response = client.post(ROOT + "/recommend", json=BRIEF, headers=AUTH)
    assert response.status_code == 200
    assert response.json()["results"] == []
