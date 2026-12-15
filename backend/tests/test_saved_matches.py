from backend.tests.test_phase1 import pair, BASE, register, TestClientWithoutStartup
from backend.scripts.phase1_admin import maintain
from backend.scripts.phase1_migrate import check
from backend.services import saved_matches
from backend.tests.test_audience_milestone import login


def test_saved_run_roundtrip(pair,monkeypatch):
    folder,runtime,c=pair
    info=register(c,"core","history.owner","enterprise").json()
    c.headers["X-CSRF-Token"]=info["csrf"]
    assert c.post(BASE+"access-request",json={}).status_code==200
    assert c.get(BASE+"promotions/1/runs").status_code==403
    maintain(folder,"link",1,info["id"],"Disposable test authority")
    promos={p["product_name"].split()[0]:p["id"] for p in c.get(BASE+"promotions").json()}
    def endpoint(name):
        return BASE+f"promotions/{promos[name]}/briefs/1/runs"
    assert c.post(endpoint("NutriBowl"),json={"enterprise_id":1}).status_code==422
    runs=[]
    for name,word,bad in [("NutriBowl","oats","skincare"),("GlowPure","serum","oats")]*2:
        response=c.post(endpoint(name),json={"limit":100})
        assert response.status_code==201,response.text[:150]
        run=response.json()
        runs.append(run)
        assert run["product_context"]["product_name"].startswith(name)
        keywords=run["nlp_context"]["extracted_keywords"]
        assert word in keywords and bad not in keywords
        assert run["status"]=="completed" and run["candidate_count"]==1300
        assert len(run["artifact_sha256"])==64 and run["ranking_weights"]
        if run["actual_mode"]=="hybrid":
            assert run["semantic_weights"]==dict(sentence_weight=.6,tfidf_weight=.4)
    assert runs[0]["input_sha256"]!=runs[1]["input_sha256"]
    assert runs[0]["input_sha256"]==runs[2]["input_sha256"]
    url=BASE+"runs/"+str(runs[0]["id"])
    assert c.get(url+"/compare/"+str(runs[1]["id"])).json()
    assert c.post(url+"/rerun",json={}).json()["rerun_of"]==runs[0]["id"]
    synthetic=c.post(endpoint("GlowPure"),json={"source":"synthetic_dataset","limit":2}).json()
    assert synthetic["actual_source"]=="synthetic_dataset"
    rows=c.get(BASE+f"runs/{synthetic['id']}/results").json()["results"]
    assert len(rows)==2 and all(r["sim_creator_id"] is None and not r["assignment_eligible"] for r in rows)
    local=c.post(endpoint("NutriBowl"),json={"source":"instagram_backend"}).json()
    assert local["candidate_count"]==100
    records=c.get(BASE+f"runs/{local['id']}/results").json()["results"]
    assert all(str(r["sim_creator_id"])==r["external_id"] for r in records)
    def broken(*args,**kwargs):
        raise RuntimeError("private diagnostic")
    monkeypatch.setattr(saved_matches,"compute",broken)
    failure=c.post(endpoint("NutriBowl"),json={})
    assert failure.status_code==503 and "private diagnostic" not in failure.text
    history=c.get(BASE+f"promotions/{promos['NutriBowl']}/runs").json()
    assert history[0]["status"]=="failed" and "private diagnostic" not in str(history)
    assert c.get(BASE+f"runs/{history[0]['id']}/results").status_code==409
    runtime.engine.dispose()
    with TestClientWithoutStartup() as fresh:
        assert fresh.get(url).status_code==401
        login(fresh,"core","history.owner")
        before=check(folder)
        assert fresh.get(url).json()==runs[0]
        page=fresh.get(url+"/results?page=2&size=5").json()
        assert len(page["results"])==5 and page["results"][0]["rank"]==6
        for row in page["results"]:
            assert row["match_autopsy"]["weighted_contributions"]
            assert row["trust_radar"]["checks"] and row["trust_radar"]["risk_level"]
            assert row["ranking_weights"]==runs[0]["ranking_weights"]
            assert "comment_text" not in str(row)
        assert before==check(folder)
    with TestClientWithoutStartup() as other:
        other.headers["X-CSRF-Token"]=register(other,"core","other.tenant","enterprise").json()["csrf"]
        assert other.post(BASE+"enterprises",json=dict(company_name="Test tenant",industry="test")).status_code==200
        for path in (url,url+"/results",url+"/compare/2"):
            assert other.get(path).status_code==404
        assert other.post(url+"/rerun",json={}).status_code==404
        assert other.post(endpoint("GlowPure"),json={}).status_code==403
