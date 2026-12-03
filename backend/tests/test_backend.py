
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.main import app
from backend.database.sim_db import Base, get_sim_db
from backend.database.core_db import CoreBase, get_core_db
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
    test_client = TestClient(app)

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


def test_enterprise_creation(client):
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


def test_promotion_creation(client):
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
