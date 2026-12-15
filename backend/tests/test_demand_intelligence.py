"""Hand-labelled regression examples, never imported into live data."""
import json
import os
from contextlib import closing
from pathlib import Path

import pytest
from sqlalchemy.orm import Session
from sqlalchemy import text

from backend.services import demand_intent as rules, demand_sources as sources
from backend.scripts.phase1_admin import maintain
from backend.scripts.phase1_snapshot import connect,recover
from backend.scripts.phase1_migrate import migrate,check
from backend.scripts.demand_release import record
from backend.tests.test_phase1 import pair,register,TestClientWithoutStartup,app
from backend.tests.test_monitoring_ingestion import (clients,clock,roster,runtime,grant,revoke,comment,worker)
from backend.database.core_db import get_core_db
from backend.database.audience_runtime import sqlite_engine

BASE="/api/enterprise/demand/"
PROMO=BASE+"promotions/1/"
RUN=PROMO+"briefs/1/runs"


@pytest.fixture(scope="module")
def vocab():
    def brief(name,category):
        return rules.vocabulary(dict(product_name=name,category=category,product_description=None,
          product_keywords=None,target_audience=None,target_locations=None,preferred_creator_niches=None,
          campaign_objective=None,campaign_budget=None))
    return brief("NutriBowl Protein Oats","Healthy Food & Nutrition"),brief("GlowPure Vitamin C Serum","Clean Skincare & Beauty")


@pytest.mark.parametrize("body,intent",[
    ("Where can I buy this?","purchase"),("I want to try this.","interest"),
    ("How much does it cost?","price"),("Can you recommend a good protein snack?","recommendation"),
    ("I have been using this and like it.","positive_experience"),
    ("This product irritated my skin.","negative_experience"),("Nice video!","general"),
    ("Click here to buy protein https://spam.test","spam"),("I won't buy oats","uncertain"),
    ("I do not want this serum","uncertain"),("???","uncertain"),
    ("ಓಟ್ಸ್ ಬೆಲೆ ಎಷ್ಟು","price"),("NutriBowl ಎಲ್ಲಿ ಸಿಗುತ್ತದೆ","purchase"),
    ("serum price eshtu","price"),("Oats or skincare, price?","uncertain")])
def test_intent(vocab,body,intent):
    assert rules.classify(body,vocab[0])["intent"]==intent


def test_relevance(vocab):
    for i,body in enumerate(("Where can I buy NutriBowl? Price?","Where can I buy GlowPure? Price?")):
        item=rules.classify(body,vocab[i])
        assert item["relevance"]=="product" and "price" in item["secondary"]
        assert rules.classify(body,vocab[1-i])["relevance"]=="none"
    assert rules.classify("Protein snack price?",vocab[0])["relevance"]=="category"
    assert rules.classify("ಓಟ್ಸ್ ಬೆಲೆ ಎಷ್ಟು",vocab[0])["language"]=="kn"
    assert rules.classify("ಓಟ್ಸ್ price?",vocab[0])["language"]=="mixed"
    assert rules.classify("Nice video!",vocab[0])["relevance"]=="none"


def authorize(folder,c):
    info=register(c,"core","demand.owner","enterprise").json()
    c.headers["X-CSRF-Token"]=info["csrf"]
    maintain(folder,"link",1,info["id"],"Disposable authority")


def fixtures(folder):
    rows=["Where can I buy NutriBowl private-marker?", "Oats price?", "I want to try protein",
          "I will buy oats", "I will buy oats","Nice video!","I won't buy oats",
          "DM me about protein","Where can I buy GlowPure?", "Protein price please?"]
    ids=[]
    with closing(connect(folder/"sim.sqlite","rw")) as db:
        for i,body in enumerate(rows):
            ids.append(db.execute("""INSERT INTO sim_comments(content_id,author_handle,text,intent_label,created_at)
                VALUES(24,?,?,'general',datetime('now'))""",("fixture"+str(i if i!=9 else 0),body)).lastrowid)
        db.commit()
    return ids


def test_demand_api(pair,monkeypatch):
    folder,rt,c=pair
    assert c.post(RUN,json={}).status_code==401
    authorize(folder,c)
    assert c.post(RUN,json={"enterprise_id":1}).status_code==422
    assert c.post(RUN,json={"source":"unknown"}).status_code==422
    assert c.post(RUN,headers={"X-CSRF-Token":"wrong"},json={}).status_code==403
    blank=c.post(RUN,json={}).json()
    assert blank["status"]=="insufficient" and blank["authorized_count"]==0
    assert blank["excluded_count"]==938
    assert c.post(RUN,json={"source":"monitoring"}).json()["actual_source"] is None
    ids=fixtures(folder)
    for i in ids[:2]:
        record(folder,1,"project",i,"fixture")
    small=c.post(RUN,json={}).json()
    assert small["status"]=="insufficient"
    assert c.get(BASE+f"runs/{small['id']}/summary").json()["summary"]["indicator"] is None
    for i in ids[2:]:
        record(folder,1,"project",i,"fixture")
    run=c.post(RUN,json={}).json()
    assert run["status"]=="completed" and run["authorized_count"]==10
    url=BASE+"runs/"+str(run["id"])
    snapshot=c.get(url+"/summary").json()
    summary=snapshot["summary"]
    assert summary["metrics"]["duplicates"]==2 and summary["metrics"]["uncertain"]==1
    assert summary["metrics"]["spam"]==1 and 0<summary["indicator"]<100
    assert summary["relevant"]==4
    analytics = "/api/enterprise/analytics?enterprise_id=1&promotion=1"
    assert c.get(analytics).json()["demand"][0]["indicator"] == summary["indicator"]
    assert "private-marker" not in str(snapshot)
    second=c.post(RUN,json={}).json()
    assert run["id"]!=second["id"] and run["fingerprint"]==second["fingerprint"]
    other=c.post(BASE+"promotions/2/briefs/1/runs",json={}).json()
    assert other["status"]=="insufficient"
    assert c.get(url+"/compare/"+str(other["id"])).status_code==409
    with TestClientWithoutStartup() as stranger:
        stranger.headers["X-CSRF-Token"]=register(stranger,"core","other.demand","enterprise").json()["csrf"]
        assert stranger.post(RUN,json={}).status_code==403
        assert stranger.get(url+"/summary").status_code==404
        assert stranger.get(PROMO+"availability?version=1").status_code==403
    before=check(folder)
    assert c.get(url+"/summary").json()==snapshot
    assert c.get(url+"/compare/"+str(second["id"])).json()["same_evidence"]
    for path in ("/creators","/categories","/intents",""):
        response=c.get(url+path)
        assert response.status_code==200 and "private-marker" not in response.text
    assert c.get(PROMO+"latest?version=1&creator_ids=3").json()["3"]["indicator"]==summary["indicator"]
    assert check(folder)==before
    with closing(connect(folder/"core.sqlite")) as db:
        assert "private-marker" not in str(db.execute("select * from audience_intent_signals").fetchall())
        for table in ("campaign_creator_assignments","ai_match_runs"):
            assert db.execute("SELECT count(*) FROM "+table).fetchone()[0]==0
    record(folder,1,"project",ids[0],"withdrawn",revoke=True)
    assert c.get(url).json()["status"]=="withheld"
    assert c.get(analytics).json()["demand"] == []
    assert c.get(url+"/summary").status_code==409
    assert c.get(PROMO+"latest?version=1&creator_ids=3").json()=={}
    def broken(*args):
        raise RuntimeError("sensitive marker")
    monkeypatch.setattr(rules,"aggregate",broken)
    failure=c.post(RUN,json={})
    assert failure.status_code==503 and "sensitive marker" not in failure.text
    failed=c.get(PROMO+"runs?version=1").json()[0]
    assert failed["status"]=="failed"
    with closing(connect(folder/"core.sqlite")) as db:
        assert db.execute("SELECT count(*) FROM audience_intent_signals WHERE run_id=?",(failed["id"],)).fetchone()[0]==0


def test_monitoring_release(runtime,clients,clock,tmp_path,monkeypatch):
    if not os.getenv("PHASE1_TEST_PAIR"):
        pytest.skip("Requires isolated core pair")
    from backend.database.demand_schema import SIM
    pairdir=recover(Path(os.environ["PHASE1_TEST_PAIR"]),tmp_path/"isolated")
    migrate(pairdir)
    with closing(connect(pairdir/"core.sqlite")) as orig, closing(connect(tmp_path/"core.sqlite","rwc")) as dst:
        orig.backup(dst)
    with runtime.transaction(write=True) as db:
        for sql in SIM:
            db.exec_driver_sql(sql)
    engine=sqlite_engine(tmp_path/"core.sqlite")
    def dependency():
        with Session(engine) as db:
            yield db
    monkeypatch.setitem(app.dependency_overrides,get_core_db,dependency)
    creator,_,audience=clients
    gid=grant(creator,clock,scopes=sources.REQUIRED)
    comment(audience,"Where can I buy protein oats? private-marker")
    worker.tick(runtime,runtime.monitoring)
    with TestClientWithoutStartup() as c:
        authorize(tmp_path,c)
        opts={"source":"monitoring"}
        assert c.post(RUN,json=opts).json()["authorized_count"]==0
        record(tmp_path,1,"monitoring",gid,"test release")
        data=c.post(RUN,json=opts).json()
        assert data["authorized_count"]==1
        path=BASE+f"runs/{data['id']}/summary"
        assert c.get(path).status_code==200 and "private-marker" not in c.get(path).text
        assert revoke(creator,gid).status_code==200
        assert c.get(path).status_code==409
        assert c.post(RUN,json=opts).json()["authorized_count"]==0
    engine.dispose()


def test_release_fences_and_synthetic_isolation(pair,monkeypatch):
    folder,runtime,c=pair
    authorize(folder,c)
    ids=fixtures(folder)
    for ref in ids[:3]:
        record(folder,1,"synthetic",ref,"disposable fictional material",days=1)
    assert c.post(RUN,json={"source":"project"}).json()["authorized_count"]==0
    synthetic=c.post(RUN,json={"source":"synthetic"}).json()
    assert synthetic["actual_source"]=="synthetic" and synthetic["authorized_content_count"]==1
    assert c.get(PROMO+"latest?version=1&creator_ids=3").json()=={}
    with pytest.raises(RuntimeError):
        record(folder,1,"project",ids[0],"conflict")
    record(folder,1,"project",ids[4],"edit check")
    data=c.post(RUN,json={}).json()
    with closing(connect(folder/"sim.sqlite","rw")) as db:
        db.execute("UPDATE sim_comments SET text='changed' WHERE id=?",(ids[4],))
        db.commit()
    assert c.get(BASE+f"runs/{data['id']}/summary").status_code==409
    stamp=sources.gate.now()
    monkeypatch.setattr(sources.gate,"now",lambda:stamp+90000)
    assert c.get(BASE+f"runs/{synthetic['id']}/summary").status_code==409
    assert c.post(RUN,json={"source":"synthetic"}).json()["authorized_count"]==0
