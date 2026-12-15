"""Run against a verified pre-migration pair, with all mutations confined to tmp_path."""
import os
import secrets
from pathlib import Path

import pytest
from fastapi import Response
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from backend.database.audience_runtime import AudienceRuntime, sqlite_engine
from backend.database.core_db import get_core_db
from backend.database.sim_db import get_sim_db
from backend.scripts.phase1_migrate import check, migrate, recover
from backend.services import audience_auth as auth, monitoring
from backend.services.analytics_contract import distribution
from backend.tests.test_audience_milestone import ORIGIN, HEADERS, app, register


@pytest.fixture
def pair(tmp_path,monkeypatch):
    if not os.getenv("PHASE1_TEST_PAIR"):
        pytest.skip("Supply a verified Phase 0 pair via PHASE1_TEST_PAIR")
    folder=tmp_path/"pair"
    recover(Path(os.environ["PHASE1_TEST_PAIR"]),folder)
    before=check(folder)
    with pytest.raises(InterruptedError):
        migrate(folder,before,interrupt=True)
    assert before==check(folder)
    migrate(folder)
    after=check(folder)
    migrate(folder)
    assert after==check(folder)
    sim,core=[sqlite_engine(folder/name) for name in ("sim.sqlite","core.sqlite")]
    runtime=AudienceRuntime(sim,secrets.token_bytes(32),[ORIGIN],loopback_http=True)
    runtime.monitoring_ready=True
    monkeypatch.setattr(app.state,"audience_runtime",runtime,raising=False)
    def dep(engine):
        def get():
            with Session(engine) as db:
                yield db
        return get
    for key,engine in ((get_core_db,core),(get_sim_db,sim)):
        monkeypatch.setitem(app.dependency_overrides,key,dep(engine))
    with TestClientWithoutStartup() as client:
        yield folder,runtime,client
    sim.dispose()
    core.dispose()


from contextlib import contextmanager


@contextmanager
def TestClientWithoutStartup():
    client=TestClient(app,base_url=ORIGIN,headers=HEADERS)
    try:
        yield client
    finally:
        client.close()


BASE="/api/enterprise/"


def test_reads(pair):
    folder,runtime,client=pair
    before=check(folder)
    for _ in range(2):
        assert len(client.get(BASE+"creators?limit=200").json())==100
        assert client.get(BASE+"overview").json()==dict(enterprises=1,promotions=2,assignments=0)
        for path in ("enterprises","promotions","assignments"):
            assert client.get(BASE+path).status_code==401
    assert before==check(folder)


def test_campaign(pair):
    folder,runtime,client=pair
    def signup(c,name):
        result=register(c,"core",name,"enterprise").json()
        c.headers["X-CSRF-Token"]=result["csrf"]
    signup(client,"phase1.owner")
    assert client.get(BASE+"enterprises").json()==[]
    assert client.get(BASE+"promotions?enterprise_id=1").status_code==403
    e=client.post(BASE+"enterprises",json=dict(company_name="Test tenant",industry="Test")).json()["id"]
    data=dict(enterprise_id=e,title="Test",category="test",product_name="Original")
    p=client.post(BASE+"promotions",json=data).json()["id"]
    detail=BASE+f"promotions/{p}"
    assert client.get(detail+"/briefs/1/recommend").status_code==422
    data["product_description"]="Nutrition and fitness"
    data["product_name"]="Revised"
    assert client.put(detail+"?expected_version=1",json=data).json()["brief_version"]==2
    assert client.get(detail+"?version=1").json()["product_name"]=="Original"
    assert client.get(detail).json()["product_name"]=="Revised"
    assert client.put(detail+"?expected_version=1",json=data).status_code==409
    before=check(folder)
    result=client.get(detail+"/briefs/2/recommend").json()
    assert result["brief_version"]==2 and result["promotion_id"]==p
    assert result["result"]["product"]=="Revised"
    assert result["result"]["instagram_candidates_evaluated"]==100
    assert check(folder)==before
    with runtime.transaction(write=True) as db:
        link=db.execute(monitoring.live_links(runtime.monitoring)).mappings().first()
        session,refresh=auth.create_session(db,runtime,"core",link["core_account_id"])
    url=BASE+f"creators/{link['creator_id']}/assign-promotion"
    offer=dict(enterprise_id=e,promotion_id=p,proposed_fee=123)
    with TestClientWithoutStartup() as other:
        signup(other,"phase1.other")
        assert other.get(detail).status_code==403
        assert other.put(detail+"?expected_version=2",json=data).status_code==403
        assert other.post(BASE+"promotions",json=data).status_code==403
        assert other.post(url,json=offer).status_code==403
    assert client.post(url,json=dict(offer,creator_source="synthetic")).status_code==422
    assert client.post(url,json=offer,headers={"X-CSRF-Token":"invalid"}).status_code==403
    res=client.post(url,json=offer)
    assert res.status_code==200,res.text
    assert client.post(url,json=offer).status_code==409
    action=BASE+f"assignments/{res.json()['id']}/transition"
    assert client.post(action,json=dict(status="active")).status_code==409
    assert client.post(action,json=dict(status="accepted")).status_code==403
    with TestClientWithoutStartup() as creator:
        response=Response()
        creator.headers["X-CSRF-Token"]=auth.issue(response,runtime,"core",session,refresh)["csrf"]
        for value in response.headers.getlist("set-cookie"):
            k,v=value.split(";")[0].split("=",1)
            creator.cookies.set(k,v)
        assert creator.get(BASE+"enterprises").status_code==403
        assert creator.get(BASE+"assignments").json()[0]["agreed_fee"] is None
        assert creator.post(action,json=dict(status="accepted")).status_code==200
    for status in ("active","completed"):
        assert client.post(action,json=dict(status=status)).status_code==200
    record=client.get(BASE+"assignments").json()[0]
    assert record["agreed_fee"]==123 and record["accepted_at"] and record["status"]=="completed"


def test_analytics(pair):
    from backend.services.instagram_ai_bridge import adapt_creators_for_ai
    from backend.models.sim_models import SimCreator
    folder,runtime,client=pair
    with Session(runtime.engine) as db:
        creators=db.query(SimCreator).filter_by(is_active=True).all()
        assert len(creators)==100
        for creator,adapted in zip(creators,adapt_creators_for_ai(creators),strict=True):
            assert adapted["reported_engagement_rate"]==round(creator.engagement_rate*100,2)
        assert sum(distribution(c.audience_location)["original_total"]>100 for c in creators)==8
        assert sum(distribution(c.audience_location)["original_total"]>100 for c in db.query(SimCreator))==10
        from backend.services.instagram_ai_bridge import analyze_instagram_creator_with_ai
        target=max(creators,key=lambda c:c.engagement_rate)
        analysis=analyze_instagram_creator_with_ai(db,target.handle,candidate_source="instagram_backend")
        assert analysis["creator"]["reported_engagement_rate"]==round(target.engagement_rate*100,2)
        assert analysis["audience_quality"]
        result=client.get("/api/sim/creators/"+str(creators[0].id)).json()
        assert result["engagement_metrics"]["stored_ratio"]==creators[0].engagement_rate


def test_contracts():
    assert monitoring.effective_status(dict(status="pending",expires_at=1),2,connected=False)=="expired"
    assert monitoring.effective_status(dict(status="approved",expires_at=3,ended_at=1),2)=="revoked"
    assert monitoring.effective_status(dict(status="pending",expires_at=3),2,connected=False)=="disconnected"
    sample=distribution({"a":60,"b":60})
    assert sample["normalized"]=={"a":50,"b":50} and sample["original_total"]==120
    assert distribution({"a":-1})["normalized"] is None


def test_maintenance(pair):
    from backend.scripts.phase1_admin import maintain
    folder,runtime,client=pair
    assert maintain(folder,"audit")==2
    assert maintain(folder,"audit")==0
    assert maintain(folder,"provision")==0
    info=register(client,"core","verified.tenant","enterprise").json()
    with runtime.transaction() as db:
        creator=db.execute(monitoring.live_links(runtime.monitoring)).mappings().first()
    with pytest.raises(RuntimeError):
        maintain(folder,"link",1,creator["core_account_id"],"ineligible")
    assert maintain(folder,"link",1,info["id"],"verified on disposable copy")==1
    assert len(client.get(BASE+"promotions").json())==2


def test_enterprise_onboarding(pair):
    from backend.scripts.phase1_admin import maintain, inspect_access
    from backend.tests.test_audience_milestone import PASSWORD, login
    folder, runtime, client = pair
    before = check(folder)
    accounts = "/api/accounts/core/"
    url = BASE+"access-request"
    assert client.get(url).status_code == 401
    data = dict(role="enterprise", username="review.owner", password=PASSWORD)
    for invalid in (dict(data, username="bad name"), dict(data, password="short")):
        assert client.post(accounts+"register", json=invalid).status_code == 422
    info = register(client, "core", data["username"], "enterprise").json()
    assert client.post(accounts+"register", json=data).status_code == 409
    assert client.get(accounts+"session").json()["id"] == info["id"]
    assert client.post(accounts+"logout", headers={"X-CSRF-Token":info["csrf"]}).status_code == 200
    assert client.get(accounts+"session").status_code == 401
    assert client.post(accounts+"login", json=dict(username=data["username"],password="wrong")).status_code == 401
    client.headers.update(login(client,"core",data["username"]))
    assert client.get(url).json()["status"] == "unlinked"
    assert client.post(url,json={"enterprise_id":1}).status_code == 422
    assert client.post(url,json={},headers={"X-CSRF-Token":"bad"}).status_code == 403
    business = dict(company_name="DealSense Partner Brands",industry="test")
    assert client.post(BASE+"enterprises",json=business).status_code == 409
    first = client.post(url,json={}).json()
    assert first["status"]=="pending" and first["account_id"]==info["id"]
    assert client.post(url,json={}).json()==first
    assert client.get(BASE+"enterprises").json()==[]
    assert client.get(BASE+"promotions?enterprise_id=1").status_code==403
    assert client.post(BASE+"enterprises",json=dict(business,company_name="Other")).status_code==409
    assert info["id"] in str(inspect_access(folder))
    assert maintain(folder,"link",1,info["id"],"Verified isolated fixture")==1
    assert client.get(url).json()["status"]=="approved"
    assert client.get(BASE+"enterprises").json()[0]["id"]==1
    products=client.get(BASE+"promotions?enterprise_id=1").json()
    assert {p["product_name"] for p in products}=={"GlowPure Vitamin C Serum","NutriBowl Protein Oats"}
    for p in products:
        assert client.get(BASE+f"promotions/{p['id']}?version=1").json()["version"]==1
    assert client.get(BASE+"assignments?enterprise_id=1").json()==[]
    after=check(folder)
    for idx, names in enumerate((("sim_creators","sim_content","sim_comments","creator_links","creator_authorizations"),
                                ("enterprises","deals_promotions","promotion_brief_versions","creator_promotion_listings"))):
        for name in names:
            assert before[idx]["table:"+name]==after[idx]["table:"+name]


def test_incremental_migration(tmp_path,monkeypatch):
    from backend.scripts import phase1_migrate as migrations
    if not os.getenv("PHASE1_TEST_PAIR"):
        pytest.skip("Requires verified baseline")
    folder=recover(Path(os.environ["PHASE1_TEST_PAIR"]),tmp_path/"incremental")
    with monkeypatch.context() as patch:
        patch.setattr(migrations,"MIGRATIONS",{1:migrations.MIGRATIONS[1]})
        migrate(folder)
    baseline=check(folder)
    with pytest.raises(InterruptedError):
        migrate(folder,baseline,interrupt=True)
    assert check(folder)==baseline
    migrate(folder,baseline)
    after=check(folder)
    assert "table:enterprise_access_requests" in after[1]
    migrate(folder)
    assert check(folder)==after
