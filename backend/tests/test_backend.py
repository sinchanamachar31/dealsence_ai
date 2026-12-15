
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.main import app
from backend.database.sim_db import Base, get_sim_db
from backend.database.core_db import CoreBase, get_core_db
from backend.api.sim_routes import _creator_payload
from backend.models.sim_models import SimCreator
from backend.models import core_models  # noqa: F401


@pytest.fixture()
def client(tmp_path: Path):
    sim_engine = create_engine(
        f"sqlite:///{(tmp_path / 'test_sim.db').as_posix()}",
        connect_args={"check_same_thread": False},
    )

    core_engine = create_engine(
        f"sqlite:///{(tmp_path / 'test_core.db').as_posix()}",
        connect_args={"check_same_thread": False},
    )

    SimSession = sessionmaker(
        autocommit=False,
        autoflush=False,
        bind=sim_engine,
    )

    CoreSession = sessionmaker(
        autocommit=False,
        autoflush=False,
        bind=core_engine,
    )

    Base.metadata.create_all(bind=sim_engine)
    CoreBase.metadata.create_all(bind=core_engine)

    def override_sim_db():
        db = SimSession()
        try:
            yield db
        finally:
            db.close()

    def override_core_db():
        db = CoreSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_sim_db] = override_sim_db
    app.dependency_overrides[get_core_db] = override_core_db

    # Do not enter TestClient as a context manager here.
    # This prevents the application's real database lifespan
    # initialization from running during these isolated tests.
    test_client = TestClient(app, base_url="http://127.0.0.1:3304")

    try:
        yield test_client
    finally:
        app.dependency_overrides.clear()
        test_client.close()
        sim_engine.dispose()
        core_engine.dispose()


def test_health_endpoints(client):
    response = client.get("/")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"

    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_public_creator_payload_does_not_expose_login_email():
    creator = SimCreator(
        id=1,
        handle="@public.profile",
        display_name="Public Profile",
        login_email="private@example.invalid",
        niche="Food",
        is_active=True,
    )

    payload = _creator_payload(creator)

    assert "login_email" not in payload


def test_match_feedback_rejects_inactive_creator():
    from unittest.mock import Mock

    from fastapi import HTTPException

    from backend.api.match_routes import MatchFeedbackRequest, create_match_feedback

    core_query = Mock()
    core_query.filter.return_value = core_query
    core_query.first.return_value = 1
    core_db = Mock()
    core_db.query.return_value = core_query

    sim_query = Mock()
    sim_query.filter.return_value = sim_query
    sim_query.first.return_value = None
    sim_db = Mock()
    sim_db.query.return_value = sim_query

    request = MatchFeedbackRequest(
        enterprise_id=1,
        sim_creator_id=2,
        product_name="Test product",
        decision="accept",
        reason="Relevant profile",
    )
    with pytest.raises(HTTPException) as error:
        create_match_feedback(request, core_db, sim_db)

    assert error.value.status_code == 404
    assert any(getattr(getattr(condition, "left", None), "key", None) == "is_active"
               for condition in sim_query.filter.call_args.args)


@pytest.fixture
def enterprise_client(client, tmp_path, monkeypatch):
    import secrets
    import sqlite3
    from backend.database.audience_runtime import AudienceRuntime, sqlite_engine
    from backend.database.audience_schema import AudienceSchema
    from backend.scripts.phase1_migrate import CORE, REQUESTS
    from backend.tests.test_audience_milestone import HEADERS, register

    with sqlite3.connect(":memory:") as migration:
        migration.execute("ATTACH DATABASE ? AS core", (str(tmp_path / "test_core.db"),))
        for sql in CORE + REQUESTS:
            migration.execute(sql)
    migration.close()
    engine = sqlite_engine(tmp_path / "test_sim.db")
    schema = AudienceSchema()
    schema.metadata.create_all(engine, tables=schema.tables)
    runtime = AudienceRuntime(engine, secrets.token_bytes(32), [HEADERS["Origin"]], loopback_http=True)
    monkeypatch.setattr(app.state, "audience_runtime", runtime, raising=False)
    client.headers.update(HEADERS)
    assert client.get("/api/enterprise/enterprises").status_code == 401
    result = register(client, "core", "enterprise.tester", "enterprise")
    client.headers["X-CSRF-Token"] = result.json()["csrf"]
    try:
        yield client
    finally:
        engine.dispose()


def test_enterprise_creation(enterprise_client):
    client = enterprise_client
    response = client.post(
        "/api/enterprise/enterprises",
        json={
            "company_name": "Test Brand",
            "industry": "Food",
            "target_categories": "food",
            "monthly_budget": 25000,
            "contact_email": "brand@example.com",
        },
    )

    assert response.status_code == 200
    assert response.json()["company_name"] == "Test Brand"


def test_promotion_creation(enterprise_client):
    client = enterprise_client
    enterprise = client.post(
        "/api/enterprise/enterprises",
        json={
            "company_name": "Promotion Brand",
            "industry": "Food",
            "target_categories": "food",
            "monthly_budget": 30000,
        },
    )

    assert enterprise.status_code == 200
    enterprise_id = enterprise.json()["id"]

    response = client.post(
        "/api/enterprise/promotions",
        json={
            "enterprise_id": enterprise_id,
            "title": "Food Campaign",
            "product_name": "Healthy Snack",
            "category": "food",
            "compensation_model": "hybrid",
            "flat_fee": 2000,
            "commission_pct": 10,
            "min_demand_score": 0,
            "status": "active",
        },
    )

    assert response.status_code == 200
    assert response.json()["product_name"] == "Healthy Snack"

    listed = client.get(
        f"/api/enterprise/promotions?enterprise_id={enterprise_id}"
    )

    assert listed.status_code == 200
    assert len(listed.json()) == 1
