from contextlib import closing
import secrets
import pytest
from fastapi.testclient import TestClient
from backend.database import audience_runtime
from backend.scripts.migrate_creator_identity import open_pair, verify_completed_identity
from backend.scripts.phase1_admin import maintain
from backend.tests.test_audience_milestone import PASSWORD, HEADERS, ORIGIN, app, register
from backend.tests.test_phase1 import pair

URL = "/api/accounts/demo/creator"


def local():
    return TestClient(app, base_url=ORIGIN, headers=HEADERS, client=("127.0.0.1", 12345))


def test_new_creator(pair, monkeypatch):
    folder, runtime, remote = pair
    monkeypatch.setattr(audience_runtime, "DEV_ROOT", folder.parent)
    secret = secrets.token_urlsafe(25)
    body = dict(display_name="Demo", niche="General", core_password=PASSWORD, social_password=secret)
    assert remote.post(URL, json=body).status_code == 403
    with closing(local()) as client, closing(local()) as other:
        assert client.post(URL, json=body).status_code == 401
        account = register(client, "core", "new.demo", "creator").json()
        client.headers["X-CSRF-Token"] = account["csrf"]
        assert client.post(URL, json=dict(body, core_password="no")).status_code == 403
        assert client.post(URL, json=dict(body, social_password=PASSWORD)).status_code == 422
        with runtime.transaction(write=True) as db:
            db.exec_driver_sql("""CREATE TRIGGER interrupt_registration BEFORE INSERT ON demo_creator_registrations
                BEGIN SELECT RAISE(ABORT,'test rollback'); END""")
        assert client.post(URL, json=body).status_code == 409
        with runtime.transaction(write=True) as db:
            assert not db.exec_driver_sql("SELECT 1 FROM social_accounts WHERE username='new.demo'").first()
            assert not db.exec_driver_sql("SELECT 1 FROM sim_creators WHERE handle='@new.demo'").first()
            db.exec_driver_sql("DROP TRIGGER interrupt_registration")
        response = client.post(URL, json=body)
        assert response.status_code == 201, response.status_code
        cid = response.json()["creator_id"]
        assert cid > 120 and not response.json()["connected"]
        assert client.post(URL, json=body).status_code == 409
        other.headers["X-CSRF-Token"] = register(other, "core", "other.demo", "creator").json()["csrf"]
        for user in (other, client):
            login = user.post("/api/accounts/social/login", json=dict(username="new.demo", password=secret))
            assert login.status_code == 200
            verify = user.post("/api/accounts/link/start", json=dict(creator_id=cid, password=PASSWORD))
            if user is other:
                assert verify.status_code == 403
                continue
            assert verify.status_code == 201
            confirm = user.post("/api/accounts/link/confirm", headers={"X-CSRF-Token": login.json()["csrf"]},
                                json={"challenge": verify.json()["challenge"]})
            assert confirm.status_code == 201
        path = f"/api/accounts/demo/creators/{cid}/profile"
        headers = {"X-CSRF-Token": login.json()["csrf"]}
        profile = {"niche":"Student Lifestyle","secondary":["Education","Productivity","Study Planning","College Life"],"interests":["Study routines","digital planners","academic organization","exam preparation","student productivity","time management"]}
        assert client.put(path, headers=headers, json=profile).status_code == 409
        assert client.put(path, headers=headers, json=dict(profile, followers=900)).status_code == 422
        assert client.put(path, json=profile).status_code == 403
        assert client.put("/api/accounts/demo/creators/1/profile", headers=headers, json=profile).status_code == 403
        with runtime.transaction() as db:
            assert db.exec_driver_sql("SELECT niche FROM sim_creators WHERE id=?", (cid,)).scalar() == "General"
        assert maintain(folder, "provision") == 1
        assert client.put(path, headers=headers, json=profile).status_code == 200
        assert maintain(folder, "provision") == 0
        runtime.engine.dispose()
        inbox = "/api/enterprise/campaigns/inbox"
        assert client.get(inbox).json()["profiles"] == [dict(creator_id=cid, handle="@new.demo", listed=True)]
        assert other.get(inbox).json()["profiles"] == []
        # Score only the disposable pair. An available listing is not sufficient.
        with closing(local()) as enterprise:
            identity = register(enterprise, "core", "demo.tenant", "enterprise").json()
            enterprise.headers["X-CSRF-Token"] = identity["csrf"]
            base = "/api/enterprise/"
            enterprise.post(base+"access-request", json={}).raise_for_status()
            maintain(folder, "link", 1, identity["id"], "Isolated onboarding test")
            run = enterprise.post(base+"promotions/1/briefs/1/runs",
                                  json={"source":"instagram_backend","limit":150})
            assert run.status_code == 201
            page = enterprise.get(base+f"runs/{run.json()['id']}/results?size=200").json()
            candidate = next(x for x in page["results"] if x["sim_creator_id"] == cid)
            assert not candidate["assignment_eligible"]
            assert candidate["eligibility_reason"] == "Below minimum demand"
            brief = {"enterprise_id":1,"title":"StudyNest Digital Study Planner","product_name":"StudyNest Digital Study Planner","category":"Education / Student Productivity","product_description":"StudyNest is a fictional local demo brand operated by DealSense Partner Brands. Its digital study planner and academic organization toolkit helps college students plan study routines, manage time and prepare for exams.","product_keywords":["digital study planner","academic organization","student productivity","study routines","exam preparation","time management"],"preferred_creator_niches":["Student Lifestyle","Education","Productivity","College Life"],"target_audience":{"interests":["college students","learners","academic productivity","study planning"]},"campaign_objective":"Promote a digital study planner through creator-generated educational content.","campaign_budget":5000,"compensation_model":"flat_fee","flat_fee":2500,"commission_pct":0,"min_demand_score":0}
            url = base+"promotions?unique_name=true"
            promotion = enterprise.post(url, json=brief)
            assert promotion.status_code == 200
            assert enterprise.post(url, json=brief).status_code == 409
            pid = promotion.json()["id"]
            run = enterprise.post(base+f"promotions/{pid}/briefs/1/runs",
                                  json={"source":"instagram_backend","limit":150})
            assert run.status_code == 201
            page = enterprise.get(base+f"runs/{run.json()['id']}/results?size=200").json()
            candidate = next(x for x in page["results"] if x["sim_creator_id"] == cid)
            assert candidate["assignment_eligible"] and candidate["display"]["content_niche"]
            assert candidate["match_autopsy"] and candidate["trust_radar"]
        with closing(open_pair(folder/"sim.sqlite", folder/"core.sqlite", "rw")) as db:
            verify_completed_identity(db)
            assert db.execute("PRAGMA foreign_key_check").fetchall() == []
            assert db.execute("""SELECT followers, engagement_rate, audience_demand_score FROM
                core.creator_promotion_listings WHERE sim_creator_id=?""", (cid,)).fetchone() == (0,0,0)
            db.execute("UPDATE sim_creators SET data_source='bogus' WHERE id=?", (cid,))
            with pytest.raises(ValueError):
                verify_completed_identity(db)
            db.rollback()


def test_reserved(pair, monkeypatch):
    folder, runtime, _ = pair
    monkeypatch.setattr(audience_runtime, "DEV_ROOT", folder.parent)
    with runtime.transaction() as db:
        reserved = db.exec_driver_sql("SELECT username_key FROM sim_usernames WHERE canonical=0 LIMIT 1").scalar()
    with closing(local()) as client:
        client.headers["X-CSRF-Token"] = register(client, "core", reserved, "creator").json()["csrf"]
        body = dict(display_name="Demo", niche="General", core_password=PASSWORD, social_password=secrets.token_urlsafe(24))
        assert client.post(URL, json=body).status_code == 409
