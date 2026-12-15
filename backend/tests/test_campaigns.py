"""Only uses recovered disposable stores and newly registered test identities."""
from datetime import datetime, timedelta, timezone

from backend.api import campaign_routes
from backend.scripts.phase1_admin import maintain
from backend.scripts.prepare_audience_demo import provision_creator
from backend.tests.test_phase1 import BASE, pair, check, register, TestClientWithoutStartup
from backend.tests.test_audience_milestone import PASSWORD, login

ROOT = BASE + "campaigns"
VIEW = ROOT + "?enterprise_id=1"


def setup_creator(runtime, client, cid):
    handle = provision_creator(runtime, cid, PASSWORD)
    social = login(client, "social", handle)
    account = register(client, "core", handle, "creator").json()
    client.headers["X-CSRF-Token"] = account["csrf"]
    challenge = client.post("/api/accounts/link/start", json={"creator_id": cid, "password": PASSWORD})
    assert challenge.status_code == 201
    response = client.post("/api/accounts/link/confirm", headers=social,
                           json={"challenge": challenge.json()["challenge"]})
    assert response.status_code == 201 and response.json()["monitoring"] is False
    return handle


def test_lifecycle(pair, monkeypatch):
    folder, runtime, enterprise = pair
    assert enterprise.get(VIEW).status_code == enterprise.get(ROOT + "/inbox").status_code == 401
    info = register(enterprise, "core", "campaign.owner", "enterprise").json()
    enterprise.headers["X-CSRF-Token"] = info["csrf"]
    enterprise.post(BASE + "access-request", json={}).raise_for_status()
    maintain(folder, "link", 1, info["id"], "Disposable test authority")
    with TestClientWithoutStartup() as artist, TestClientWithoutStartup() as other, TestClientWithoutStartup() as stranger:
        setup_creator(runtime, artist, 26)
        setup_creator(runtime, other, 27)
        stranger.headers["X-CSRF-Token"] = register(stranger, "core", "another.owner", "enterprise").json()["csrf"]
        assert stranger.get(VIEW).status_code == 403
        assert enterprise.get(ROOT + "/inbox").status_code == 403
        assert artist.get(VIEW).status_code == 403

        def post(client, path, body=None, code=200):
            response = client.post(ROOT + path, json=body)
            assert response.status_code == code, response.text[:200]
            return response.json().get("id")

        def view():
            return enterprise.get(VIEW).json()["campaigns"][0]

        def inbox(client=artist):
            return client.get(ROOT + "/inbox").json()

        run = enterprise.post(BASE + "promotions/2/briefs/1/runs", json={"limit": 200}).json()
        results = enterprise.get(BASE + f"runs/{run['id']}/results?size=200").json()["results"]
        fake = next(x for x in results if x["sim_creator_id"] is None)
        before = check(folder)
        today = datetime.now(timezone.utc)
        end = (today + timedelta(days=5)).date().isoformat()
        tasks = [dict(kind=k, description="Demo", due_date=end) for k in ["post", "story"]]
        data = dict(name="Launch", objective="Review", requirements="Test", promotion_id=2, brief_version=1,
                    start_date="2020-01-01", end_date=end, currency="INR", budget=100, deliverables=tasks)
        post(stranger, "", data, 403)
        assert post(enterprise, "", data) == 1
        post(stranger, "/1/state/READY", code=403)
        post(enterprise, "/1/state/COMPLETED", code=409)
        post(enterprise, "/1/state/READY")
        choice = next(x for x in view()["eligible"] if x["sim_creator_id"] == 26)
        offer = dict(result_id=choice["result_id"], fee=75, terms="Draft test",
                     deadline=(today + timedelta(days=1)).isoformat(), deliverables=tasks)
        post(enterprise, "/1/invitations", dict(offer, result_id=fake["id"]), 409)

        def send():
            key = post(enterprise, "/1/invitations", offer)
            url = f"/invitations/{key}/"
            post(enterprise, "/1/invitations", offer, 409)
            post(enterprise, url + "send")
            post(enterprise, url + "send")
            return url

        url = send()
        post(enterprise, url + "cancel")
        post(artist, url + "accept", code=409)
        url = send()
        post(artist, url + "decline")
        url = send()
        with monkeypatch.context() as patch:
            patch.setattr(campaign_routes, "now", lambda: (today + timedelta(days=2)).isoformat())
            assert inbox()["invitations"][0]["status"] == "EXPIRED"
            post(artist, url + "accept", code=409)
        post(enterprise, url + "cancel")
        url = send()
        post(other, url + "accept", code=403)
        post(enterprise, url + "accept", code=403)
        assert not inbox(other)["invitations"] and not inbox(other)["notifications"]
        analytics = BASE+"analytics"
        query = "?enterprise_id=1"
        for path in ("", "/reports/overview", "/results/1"):
            assert artist.get(analytics+path+query).status_code == 403
            assert stranger.get(analytics+path+query).status_code == 403
        assert enterprise.get(analytics+query+"&campaign=999").status_code == 404
        assert enterprise.get(analytics+query+"&start=2026-01-01&end=2025-01-01").status_code == 422
        saved_state = check(folder)
        selection = query+"&campaign=1&creator=26&invitation=SENT"
        selected = enterprise.get(analytics+selection).json()
        assert selected["metrics"]["pending"] == selected["metrics"]["sent"] == 1
        assert selected["metrics"]["progress"] == 0 and selected["metrics"]["acceptance_rate"] == 0
        assert selected["financials"][0]["unallocated"] == 25
        assert selected["financials"][0]["committed"] == 0
        assert selected["candidates"][0]["id"] == choice["result_id"]
        assert any(n["title"]=="Awaiting creator response" for n in selected["insights"])
        assert selected["demand"] == []
        for kind in ("overview","campaigns","creators","recommendations","invitations"):
            report = enterprise.get(analytics+"/reports/"+kind+selection)
            assert report.status_code == 200 and "DealSense AI" in report.text
            assert "creator_account_id" not in report.text and "link_id" not in report.text
            assert enterprise.get(analytics+"/reports/"+kind+selection+"&output=print").json()["rows"]
        assert check(folder) == saved_state
        notice = inbox()["notifications"][0]["id"]
        post(other, f"/notifications/{notice}/read", code=404)
        post(artist, f"/notifications/{notice}/read")
        assert inbox()["notifications"][0]["read_at"]
        assert not view()["metrics"]["confirmed"]
        with monkeypatch.context() as patch:
            original = campaign_routes.add

            def fail(ctx, table, **fields):
                if table == "campaign_deliverables":
                    campaign_routes.require(False)
                return original(ctx, table, **fields)
            patch.setattr(campaign_routes, "add", fail)
            post(artist, url + "accept", code=409)
            assert view()["invitations"][0]["status"] == "SENT"
        post(artist, url + "accept")
        post(artist, url + "accept")
        item = inbox()["invitations"][0]
        assert item["assignment"] == "CONFIRMED" and item["assignment_id"] == 1
        assert enterprise.post(BASE+"assignments/1/transition", json={"status":"active"}).status_code == 409
        post(enterprise, "/1/state/ACTIVE")
        post(enterprise, "/1/state/PAUSED")
        submit = "/deliverables/1/submit"
        post(artist, submit, dict(content_id=100), 409)
        post(enterprise, "/1/state/ACTIVE")
        post(enterprise, "/1/state/COMPLETED", code=409)
        post(other, submit, dict(content_id=100), 403)
        post(artist, submit, dict(content_id=1), 422)
        post(artist, submit, dict(content_id=100))
        review = "/deliverables/1/review"
        approve = dict(status="APPROVED", feedback="Looks good")
        post(stranger, review, approve, 403)
        post(enterprise, review, dict(status="CHANGES_REQUESTED", feedback="Add context"))
        post(artist, submit, dict(content_id=100))
        assert inbox()["invitations"][0]["tasks"][0]["status"] == "RESUBMITTED"
        post(enterprise, review, approve)
        assert view()["metrics"]["completion"] == 50
        post(artist, "/deliverables/2/submit", dict(reference="https://example.org/demo"))
        post(enterprise, "/deliverables/2/review", approve)
        post(enterprise, "/1/state/COMPLETED")
        runtime.engine.dispose()
        saved = check(folder)
        final = view()
        stats = enterprise.get(analytics+query).json()
        assert stats["metrics"]["accepted"] == 1 and stats["metrics"]["acceptance_rate"] == 25
        assert stats["metrics"]["completed"] == 1 and stats["metrics"]["progress"] == 100
        assert stats["metrics"]["revision_rate"] == 50 and stats["metrics"]["approval_rate"] == 100
        assert stats["financials"][0]["commitment_per_approved"] == 37.5
        assert final["metrics"] == dict(sent=4, accepted=1, confirmed=1, acceptance=25, submitted=0,
                                       pending=0, approved=2, total=2, completion=100)
        assert inbox()["invitations"][0]["assignment"] == "COMPLETED"
        first, second = final["invitations"][0]["tasks"]
        assert first["source"] == "sim_content" and first["content_id"] == 100
        assert second["likes"] is None and second["source"] is None
        assert "conversions" not in final["metrics"]
        assert check(folder) == saved
        for index, tables in enumerate([["monitoring_grants", "demand_releases", "sim_comments"],
                                        ["ai_match_results", "ai_match_runs", "audience_analysis_runs"]]):
            for table in tables:
                assert before[index]["table:"+table] == saved[index]["table:"+table]

        # Released listing can collaborate again. Persist expiration on a write,
        # then reject a different submission and cancel the unfulfilled plan.
        assert post(enterprise, "", dict(data, name="Second")) == 2
        post(enterprise, "/2/state/READY")
        post(enterprise, "/2/state/ACTIVE")
        iid = post(enterprise, "/2/invitations", offer)
        post(enterprise, f"/invitations/{iid}/send")
        with monkeypatch.context() as patch:
            patch.setattr(campaign_routes, "now", lambda: (today + timedelta(days=2)).isoformat())
            post(enterprise, "/2/state/PAUSED")
        assert view()["invitations"][0]["status"] == "EXPIRED"
        post(enterprise, "/2/state/ACTIVE")
        iid = post(enterprise, "/2/invitations", offer)
        post(enterprise, f"/invitations/{iid}/send")
        post(artist, f"/invitations/{iid}/accept")
        did = inbox()["invitations"][0]["tasks"][0]["id"]
        post(artist, f"/deliverables/{did}/submit", dict(reference="https://example.org/new"))
        post(enterprise, f"/deliverables/{did}/review", dict(status="REJECTED", feedback="Wrong product"))
        post(enterprise, "/2/state/COMPLETED", code=409)
        post(enterprise, "/2/state/CANCELLED")
        assert inbox()["invitations"][0]["assignment"] == "CANCELLED"
        assert inbox()["invitations"][0]["tasks"][0]["status"] == "REJECTED"
        post(enterprise, "/2/state/ACTIVE", code=409)
