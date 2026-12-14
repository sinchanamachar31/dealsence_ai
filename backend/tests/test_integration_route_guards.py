"""Exercise the integrated router without lifespan, databases or migrations."""
import pytest
from fastapi.testclient import TestClient

from backend.main import (
    _is_postgres_read_only_post,
    _validate_runtime_configuration,
    app,
)
from backend.core.config import settings


@pytest.mark.parametrize("runtime", ["pg_runtime", "audience_runtime"])
def test_protected_modes_reject_legacy_dependencies(monkeypatch, runtime):
    monkeypatch.setattr(app.state, runtime, object(), raising=False)
    paths = {
        "/api/match": "POST",
        "/api/match/whatif": "POST",
        "/api/match/baseline": "GET",
        "/api/match/feedback": "POST",
        "/api/match/feedback/summary": "GET",
        "/api/creator/{sim_creator_id}/respond": "POST",
    }
    registered = {(route.path, method) for route in app.routes
                  for method in getattr(route, "methods", ())}
    assert set(paths.items()) <= registered
    assert ("/api/instagram/recommend", "POST") in registered
    client = TestClient(app)
    try:
        for path, method in paths.items():
            response = client.request(method, path.format(sim_creator_id=1))
            assert response.status_code == 501, path
            assert response.json()["detail"] == "Legacy workflows are disabled in this mode."
    finally:
        client.close()


def test_postgres_only_allows_reviewed_read_only_instagram_posts(monkeypatch):
    monkeypatch.setattr(app.state, "pg_runtime", object(), raising=False)
    registered_posts = {
        route.path
        for route in app.routes
        if route.path.startswith("/api/instagram/")
        and "POST" in getattr(route, "methods", ())
    }
    assert registered_posts
    assert all(_is_postgres_read_only_post(path) for path in registered_posts)

    client = TestClient(app)
    try:
        response = client.post("/api/instagram/unreviewed-mutation", json={})
        assert response.status_code == 501
        assert response.json()["detail"] == "PostgreSQL foundation mode is read-only."
    finally:
        client.close()


def test_deployed_configuration_fails_closed_without_secure_postgres_settings(monkeypatch):
    monkeypatch.setattr(settings, "app_env", "production")
    monkeypatch.setattr(settings, "cors_origins", ["http://localhost:3000"])
    with pytest.raises(RuntimeError, match="SQLite is restricted"):
        _validate_runtime_configuration("sqlite")
    with pytest.raises(RuntimeError, match="HTTPS origins"):
        _validate_runtime_configuration("postgresql")

    monkeypatch.setattr(settings, "cors_origins", ["https://app.example.com"])
    monkeypatch.setenv("DEALSENSE_STUDIO_READ_TOKEN", "short")
    with pytest.raises(RuntimeError, match="Studio read token"):
        _validate_runtime_configuration("postgresql")

    monkeypatch.setenv("DEALSENSE_STUDIO_READ_TOKEN", "a" * 48)
    _validate_runtime_configuration("postgresql")
