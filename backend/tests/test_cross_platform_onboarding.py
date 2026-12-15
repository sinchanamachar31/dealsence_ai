"""Origin separation and the single-use creator handoff on disposable SQLite."""
from contextlib import closing

from fastapi.testclient import TestClient

from backend.main import app
from backend.scripts.onboarding_dev import migrate
from backend.scripts.prepare_audience_demo import provision_creator
from backend.tests.test_audience_milestone import PASSWORD, login, register, roster
from backend.tests.test_monitoring_ingestion import clock, runtime


def test_split_origin_and_single_use_handoff(runtime):
    migrate(runtime)
    runtime.onboarding_ready = True
    social = "http://localhost:3000"
    core = "http://localhost:3001"
    runtime.platform_origins = {"social": social, "core": core}
    runtime.origins = frozenset((social, core))
    name = provision_creator(runtime, 2, PASSWORD)
    wrong_name = provision_creator(runtime, 3, PASSWORD)
    intent = {"X-DealSense-Intent": "account-action"}
    with closing(TestClient(app, base_url="http://localhost:8000", headers=intent)) as client:
        client.headers["Origin"] = core
        core_csrf = {"X-CSRF-Token": register(client, "core", "onboarding.creator", "creator").json()["csrf"]}
        assert client.get("/api/accounts/social/session").status_code == 403
        assert client.post("/api/onboarding/core/start", json={}).status_code == 403
        assert client.post("/api/onboarding/core/start", headers=core_csrf, json={}).status_code == 422
        result = client.post("/api/onboarding/core/start", headers=core_csrf, json={"instagram_username": name})
        assert result.json() == {"authorization_url": social + "/authorize"}
        assert "HttpOnly" in result.headers["set-cookie"] and "SameSite=strict" in result.headers["set-cookie"]
        ticket = client.cookies.get("ds_local_creator_handoff")
        assert ticket and ticket not in result.text

        client.headers["Origin"] = social
        signed_out = client.get("/api/onboarding/social").json()
        assert signed_out["expected"]["id"] == 2 and signed_out["can_decide"] is False
        wrong_csrf = login(client, "social", wrong_name)
        mismatch = client.get("/api/onboarding/social").json()
        assert mismatch["expected"]["id"] == 2 and mismatch["current"]["id"] == 3 and not mismatch["can_decide"]
        for attempted in (2, 3):
            assert client.post("/api/onboarding/social/decision", headers=wrong_csrf,
                               json={"approve": True, "creator_id": attempted}).status_code == 403
        assert client.post("/api/accounts/social/logout", headers=wrong_csrf).status_code == 200
        social_csrf = login(client, "social", name)
        preview = client.get("/api/onboarding/social").json()
        assert preview["expected"]["id"] == preview["current"]["id"] == 2 and preview["can_decide"]
        assert client.get("/api/onboarding/social", headers={"X-DealSense-Account": "another-account"}).status_code == 409
        assert preview["history_days"] == 0
        assert client.get("/api/accounts/core/session").status_code == 403
        assert client.post("/api/onboarding/social/decision", json={"approve": True, "creator_id": 2}).status_code == 403
        rejected = client.post("/api/onboarding/social/decision", headers=social_csrf, json={"approve": True, "creator_id": 1})
        assert rejected.status_code == 403
        approved = client.post("/api/onboarding/social/decision", headers=social_csrf, json={"approve": True, "creator_id": 2})
        assert approved.json() == {"approved": True, "callback_url": core + "/dealsense/creator/onboarding"}
        client.cookies.set("ds_local_creator_handoff", ticket)
        replay = client.post("/api/onboarding/social/decision", headers=social_csrf, json={"approve": True, "creator_id": 2})
        assert replay.status_code == 404


def test_decline_cancel_expiry_and_scheduled_reauthorization(runtime, clock):
    migrate(runtime)
    runtime.onboarding_ready = True
    social, core = "http://localhost:3000", "http://localhost:3001"
    runtime.platform_origins = {"social": social, "core": core}
    runtime.origins = frozenset((social, core))
    profile = provision_creator(runtime, 2, PASSWORD)
    with closing(TestClient(app, base_url="http://localhost:8000", headers={
        "X-DealSense-Intent": "account-action", "Origin": core,
    })) as client:
        auth_core = {"X-CSRF-Token": register(client, "core", "onboarding.controls", "creator").json()["csrf"]}
        client.headers["Origin"] = social
        auth_social = login(client, "social", profile)

        def begin():
            client.headers["Origin"] = core
            response = client.post("/api/onboarding/core/start", headers=auth_core,
                                   json={"instagram_username": profile})
            assert response.status_code == 200
            return client.cookies.get("ds_local_creator_handoff")

        def decide(approve):
            client.headers["Origin"] = social
            return client.post("/api/onboarding/social/decision", headers=auth_social,
                               json={"approve": approve, "creator_id": 2})

        begin()
        assert decide(False).json() == {"approved": False, "callback_url": core + "/dealsense/creator/connected"}
        client.headers["Origin"] = core
        assert client.get("/api/monitoring/core").json() == []

        ticket = begin()
        assert client.post("/api/onboarding/core/cancel", headers=auth_core).status_code == 200
        client.cookies.set("ds_local_creator_handoff", ticket)
        assert decide(True).status_code == 404
        client.cookies.delete("ds_local_creator_handoff")

        begin()
        clock[0] += 601
        assert decide(True).status_code == 404

        begin()
        assert decide(True).status_code == 200
        clock[0] += 1
        client.headers["Origin"] = core
        link = client.get("/api/monitoring/core").json()[0]
        grant = link["grants"][0]
        client.headers["Origin"] = social
        revoked = client.post("/api/monitoring/social/links/" + link["id"] + "/grants/" + grant["id"] + "/revoke",
                              headers=auth_social)
        assert revoked.status_code == 200
        client.headers["Origin"] = core
        assert client.get("/api/monitoring/core/grants/" + grant["id"] + "/observations").status_code == 404

        begin()
        assert decide(True).status_code == 200
        client.headers["Origin"] = core
        grants = client.get("/api/monitoring/core").json()[0]["grants"]
        assert grants[0]["version"] == grant["version"] + 1 and grants[0]["history_since"] is None
        assert grants[1]["status"] == "revoked"
