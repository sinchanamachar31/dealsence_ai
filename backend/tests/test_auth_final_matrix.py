"""Opt-in authenticated creator matrix against disposable SQLite data."""
from contextlib import closing
import csv
import os
from pathlib import Path
import secrets
import shutil

from fastapi.testclient import TestClient
import pytest

from backend.database.audience_runtime import AudienceRuntime, sqlite_engine
from backend.main import app
from backend.scripts.onboarding_dev import migrate
from backend.services import audience_auth as auth, monitoring

SOCIAL = "http://localhost:3000"
CORE = "http://localhost:3001"


def pytest_generate_tests(metafunc):
    if "creator_id" not in metafunc.fixturenames:
        return
    credentials = os.getenv("DEALSENSE_TEST_CREATOR_CSV")
    if not credentials:
        metafunc.parametrize("creator_id", [pytest.param(None, marks=pytest.mark.skip("Opt-in private creator fixture"))])
        return
    with Path(credentials).open(encoding="utf-8-sig", newline="") as handle:
        ids = [int(row["stable_creator_id"]) for row in csv.DictReader(handle)]
    assert len(ids) == len(set(ids)) == 35
    metafunc.parametrize("creator_id", ids)


@pytest.fixture(scope="module")
def fixture(tmp_path_factory):
    source = Path(os.environ["DEALSENSE_TEST_CREATOR_DB"]).resolve()
    assert source.parent.parent.name == "audience-development" and source.parent.name == "auth-final-qa"
    copy = tmp_path_factory.mktemp("creator-matrix") / "sim.sqlite"
    shutil.copyfile(source, copy)
    runtime = AudienceRuntime(sqlite_engine(copy), secrets.token_bytes(48), [SOCIAL, CORE], loopback_http=True)
    migrate(runtime)
    runtime.monitoring_ready = runtime.onboarding_ready = True
    runtime.platform_origins = {"social": SOCIAL, "core": CORE}
    with Path(os.environ["DEALSENSE_TEST_CREATOR_CSV"]).open(encoding="utf-8-sig", newline="") as handle:
        records = {int(row["stable_creator_id"]): row for row in csv.DictReader(handle)}
    saved = getattr(app.state, "audience_runtime", None)
    app.state.audience_runtime = runtime
    try:
        yield records
    finally:
        app.state.audience_runtime = saved
        runtime.engine.dispose()


def require(condition, stage):
    if not condition:
        pytest.fail(stage, pytrace=False)


def client_for(creator_id, origin):
    return TestClient(app, base_url="http://localhost:8000",
                      client=(f"127.0.1.{creator_id}", 53000),
                      headers={"Origin": origin, "X-DealSense-Intent": "account-action"})


def social_login(client, row):
    result = client.post("/api/accounts/social/login",
                         json={"username": row["instagram_username"], "password": row["working_demo_password"]})
    require(result.status_code == 200, "Valid Instagram credential was not accepted")
    session = result.json()
    require((session["role"], session["id"], session["username"]) ==
            ("creator", row["social_authentication_user_id"], auth.username(row["instagram_username"])),
            "Instagram session does not own the expected account")
    return {"X-CSRF-Token": session["csrf"]}


def test_demo_creator_credentials_and_logout(creator_id, fixture):
    row = fixture[creator_id]
    with closing(client_for(creator_id, SOCIAL)) as client:
        bad = client.post("/api/accounts/social/login", json={
            "username": row["instagram_username"], "password": secrets.token_urlsafe(28),
        })
        require(bad.status_code == 401, "Wrong password was not rejected")
        headers = social_login(client, row)
        owned = client.get("/api/accounts/social/profiles/owned")
        require(owned.status_code == 200 and owned.json() == [{"id": creator_id, "handle": row["instagram_username"]}],
                "Instagram ownership is not uniquely bound to the stable creator ID")
        profile = client.get("/api/sim/creators/" + auth.username(row["instagram_username"]))
        require(profile.status_code == 200 and profile.json()["id"] == creator_id and bool(profile.json()["contents"]),
                "Existing public profile content is unavailable")
        slug = profile.json()["contents"][0]["content_slug"]
        require(client.get("/api/sim/content/" + slug).status_code == 200, "Existing public content could not be opened")
        require(client.post("/api/accounts/social/logout", headers=headers).status_code == 200, "Instagram logout failed")
        require(client.get("/api/accounts/social/session").status_code == 401, "Instagram session survived logout")


def test_demo_creator_authorization_and_commercial_isolation(creator_id, fixture, monkeypatch):
    row = fixture[creator_id]
    with closing(client_for(creator_id, CORE)) as client:
        signup = client.post("/api/accounts/core/register", json={
            "username": f"qa.matrix.{creator_id}", "password": secrets.token_urlsafe(28), "role": "creator",
        })
        require(signup.status_code == 201, "Independent DealSense registration failed")
        core_csrf = {"X-CSRF-Token": signup.json()["csrf"]}
        start = client.post("/api/onboarding/core/start", headers=core_csrf,
                            json={"instagram_username": row["instagram_username"]})
        require(start.status_code == 200 and start.json()["authorization_url"] == SOCIAL + "/authorize",
                "DealSense did not return the configured Instagram destination")
        client.headers["Origin"] = SOCIAL
        social_csrf = social_login(client, row)
        preview = client.get("/api/onboarding/social").json()
        require(preview.get("can_decide") is True and preview["expected"]["id"] == preview["current"]["id"] == creator_id,
                "Authorization preview bound a different Instagram creator")
        approved = client.post("/api/onboarding/social/decision", headers=social_csrf,
                               json={"approve": True, "creator_id": creator_id})
        require(approved.status_code == 200 and approved.json() ==
                {"approved": True, "callback_url": CORE + "/dealsense/creator/onboarding"},
                "Expected creator could not approve or the callback changed")
        client.headers["Origin"] = CORE
        links = client.get("/api/monitoring/core").json()
        require(len(links) == 1 and links[0]["creator_id"] == creator_id and len(links[0]["grants"]) == 1,
                "The new account did not receive exactly its own scoped grant")
        grant = links[0]["grants"][0]
        require(set(grant["scopes"]) == monitoring.READ_SCOPES and grant["history_since"] is None,
                "Approval expanded the prospective-only scope")
        current = monitoring.now()
        monkeypatch.setattr(monitoring, "now", lambda: max(current, grant["starts_at"]))
        niche = "Verified creator fixture " + str(creator_id)
        result = client.put("/api/onboarding/core/commercial", headers=core_csrf,
                            json={"declared_niche": niche, "expected_compensation": str(creator_id) + ".10"})
        require(result.status_code == 200, "Commercial onboarding did not save")
        state = client.get("/api/onboarding/core").json()
        require(state["linked_profile"]["id"] == creator_id and state["commercial"]["declared_niche"] == niche
                and state["commercial"]["expected_fee_minor"] == creator_id * 100 + 10,
                "Commercial preferences were returned for the wrong account")
        require(client.post("/api/accounts/core/logout", headers=core_csrf).status_code == 200, "DealSense logout failed")
        require(client.get("/api/onboarding/core").status_code == 401, "Private dashboard access survived logout")
        client.headers["Origin"] = SOCIAL
        require(client.get("/api/accounts/social/session").status_code == 200, "DealSense logout ended Instagram session")
