"""Tenant-scoped aggregate demand API. No raw observation or signal routes."""
from collections import defaultdict
import json
from typing import Literal

from fastapi import APIRouter,Depends,HTTPException,Query
from sqlalchemy import text

from backend.api.enterprise_routes import owner, get_brief, now, Input
from backend.services import demand_intent as rules, demand_sources as sources
from backend.services.saved_matches import digest,encode

router=APIRouter(prefix="/api/enterprise/demand",tags=["Audience demand"])
Source=Literal["project","synthetic","monitoring"]


class Analyze(Input):
    source: Source="project"


def insert(core,table,rows):
    if rows:
        keys=list(rows[0])
        core.execute(text(f"INSERT INTO {table} ("+",".join(keys)+") VALUES ("+
                          ",".join(":"+k for k in keys)+")"),rows)


def process(ctx,brief,source,rid):
    core=ctx[3]
    availability,items=sources.collect(ctx,brief["enterprise_id"],source,True)
    vocab=rules.vocabulary(brief) if items else None
    signals=[]
    groups=defaultdict(list)
    names={}
    seen=set()
    for item in items:
        body=item.pop("body")
        author=item.pop("author")
        cid=item["creator_id"]
        names[cid]=item.pop("name")
        classification=rules.classify(body,vocab)
        keys={("text",rules.normalize(body))}
        if author:
            keys.add(("actor",str(author).casefold().strip()))
        accepted=classification["intent"] not in ("spam","uncertain") and classification["confidence"]>=rules.THRESHOLD
        included=int(accepted and not keys.intersection(seen))
        if accepted:
            seen.update(keys)
        signal=dict(**item,**classification,run_id=rid,source=source,included=included)
        signals.append(signal)
        groups[cid].append(signal)
    insert(core,"audience_intent_signals",[dict(s,secondary=encode(s["secondary"])) for s in signals])
    end=now()
    snapshots=[]
    # Zero is the promotion-wide grouping key, never a creator identity.
    for cid,rows in [(0,signals),*groups.items()]:
        stats=rules.aggregate(rows)
        for key in ("counts","secondary_counts","metrics"):
            stats[key]=encode(stats[key])
        snapshots.append(dict(run_id=rid,creator_id=cid,creator_name=names.get(cid),category=brief["category"],
            enterprise_id=brief["enterprise_id"],promotion_id=brief["promotion_id"],created_at=end,**stats))
    insert(core,"audience_demand_snapshots",snapshots)
    overall=snapshots[0]
    status="completed" if overall["indicator"] is not None else "insufficient"
    core.execute(text("""UPDATE audience_analysis_runs SET status=:status,completed_at=:end,actual_source=:src,
        candidate_count=:cand,authorized_count=:n,candidate_content_count=:posts,
        authorized_content_count=:visible_posts,classified_count=:classified,excluded_count=:excluded,
        uncertain_count=:uncertain,fingerprint=:fp WHERE id=:id"""),dict(
        status=status,end=end,src=source if signals else None,cand=availability["candidates"],n=len(signals),
        posts=availability["candidate_content_count"],visible_posts=len({s["content_id"] for s in signals}),
        classified=sum(s["intent"]!="uncertain" for s in signals),excluded=availability["candidates"]-overall["eligible"],
        uncertain=sum(s["intent"]=="uncertain" for s in signals),id=rid,
        fp=digest([brief["promotion_id"],brief["version"],vocab,source,rules.VERSION,
                   [{k:v for k,v in s.items() if k!="run_id"} for s in signals]])))
    run=fetch(ctx,rid)
    if run["status"]=="withheld":
        raise ValueError("Evidence no longer available")
    return run


@router.get("/promotions/{pid}/availability")
def availability(pid:int,version:int=Query(gt=0),ctx=Depends(owner)):
    brief=get_brief(ctx,pid,version)
    return [sources.collect(ctx,brief["enterprise_id"],s)[0] for s in sources.SOURCES]


@router.post("/promotions/{pid}/briefs/{version}/runs",status_code=201)
def analyze(pid:int,version:int,form:Analyze,ctx=Depends(owner)):
    brief=get_brief(ctx,pid,version)
    core=ctx[3]
    config=dict(minimum=rules.MINIMUM,threshold=rules.THRESHOLD,limit=sources.LIMIT,
                strengths=rules.STRENGTH,category=brief["category"])
    rid=core.scalar(text("""INSERT INTO audience_analysis_runs(enterprise_id,promotion_id,brief_version,
        requested_by,requested_source,engine_version,taxonomy_version,config,status,started_at)
        VALUES(:e,:p,:v,:a,:s,:engine,:taxonomy,:config,'running',:t) RETURNING id"""),
        dict(e=brief["enterprise_id"],p=pid,v=version,a=ctx[0]["account_id"],s=form.source,
             engine=rules.VERSION,taxonomy=rules.TAXONOMY,config=encode(config),t=now()))
    # The sim writer reservation protects releases and grants until the core commit.
    core.commit()
    try:
        core.execute(text("BEGIN IMMEDIATE"))
        result=process(ctx,brief,form.source,rid)
        core.commit()
        return result
    except Exception:
        core.rollback()
        core.execute(text("""UPDATE audience_analysis_runs SET status='failed',completed_at=:t,
            failure='Analysis unavailable. Check source permissions and retry.' WHERE id=:id AND status='running'"""),
            dict(t=now(),id=rid))
        core.commit()
        raise HTTPException(503,f"Analysis {rid} failed. No snapshot published.") from None


def safe(ctx,row):
    data=dict(row)
    data.pop("requested_by")
    data["config"]=json.loads(data["config"])
    if data["status"] in ("completed","insufficient") and not sources.permitted(ctx,data):
        return dict(id=data["id"],status="withheld",started_at=data["started_at"],
                    requested_source=data["requested_source"],brief_version=data["brief_version"])
    return data


def fetch(ctx,rid,published=False):
    row=ctx[3].execute(text("""SELECT r.* FROM audience_analysis_runs r JOIN enterprise_owners o
        ON o.enterprise_id=r.enterprise_id WHERE r.id=:r AND o.account_id=:a"""),
        dict(r=rid,a=ctx[0]["account_id"])).mappings().first()
    if not row:
        raise HTTPException(404,"Analysis unavailable.")
    run=safe(ctx,row)
    if published and run["status"] not in ("completed","insufficient"):
        raise HTTPException(409,"Snapshot unavailable or permission withdrawn.")
    return run


def snapshot(row):
    data=dict(row)
    for key in ("counts","secondary_counts","metrics"):
        data[key]=json.loads(data[key])
    return data


def overall(ctx,rid):
    return snapshot(ctx[3].execute(text("""SELECT * FROM audience_demand_snapshots
        WHERE run_id=:r AND creator_id=0"""),dict(r=rid)).mappings().one())


@router.get("/promotions/{pid}/runs")
def history(pid:int,version:int=Query(gt=0),page:int=Query(1,ge=1,le=100000),
            size:int=Query(10,ge=1,le=25),ctx=Depends(owner)):
    brief=get_brief(ctx,pid,version)
    rows=ctx[3].execute(text("""SELECT * FROM audience_analysis_runs
        WHERE promotion_id=:p AND brief_version=:v AND enterprise_id=:e ORDER BY id DESC LIMIT :n OFFSET :o"""),
        dict(p=pid,v=version,e=brief["enterprise_id"],n=size,o=(page-1)*size)).mappings()
    return [safe(ctx,row) for row in rows]


@router.get("/runs/{rid}")
def status(rid:int,ctx=Depends(owner)):
    return fetch(ctx,rid)


@router.get("/runs/{rid}/summary")
def summary(rid:int,ctx=Depends(owner)):
    run=fetch(ctx,rid,True)
    return dict(run=run,summary=overall(ctx,rid))


@router.get("/runs/{rid}/creators")
def creators(rid:int,page:int=Query(1,ge=1,le=100000),size:int=Query(20,ge=1,le=50),ctx=Depends(owner)):
    run=fetch(ctx,rid,True)
    rows=ctx[3].execute(text("""SELECT * FROM audience_demand_snapshots WHERE run_id=:r AND creator_id>0
        ORDER BY indicator DESC,creator_id LIMIT :n OFFSET :o"""),dict(r=rid,n=size,o=(page-1)*size)).mappings()
    return [dict(snapshot(r),authorization="Active aggregate release" if run["actual_source"]=="monitoring"
                 else "Record release only") for r in rows]


@router.get("/runs/{rid}/categories")
def categories(rid:int,ctx=Depends(owner)):
    fetch(ctx,rid,True)
    data=overall(ctx,rid)
    return [dict(category=data["category"],product=data["metrics"]["product"],
                 category_only=data["metrics"]["category"],relevant=data["relevant"])]


@router.get("/runs/{rid}/intents")
def intents(rid:int,ctx=Depends(owner)):
    fetch(ctx,rid,True)
    data=overall(ctx,rid)
    return dict(primary=data["counts"],secondary=data["secondary_counts"],metrics=data["metrics"])


@router.get("/runs/{rid}/compare/{previous}")
def compare(rid:int,previous:int,ctx=Depends(owner)):
    a,b=[fetch(ctx,i,True) for i in (rid,previous)]
    if rid==previous or any(a[k]!=b[k] for k in ("enterprise_id","promotion_id","brief_version",
            "requested_source","engine_version","taxonomy_version","config")):
        raise HTTPException(409,"Choose distinct compatible runs.")
    return dict(selected=overall(ctx,rid),comparison=overall(ctx,previous),
                same_evidence=a["fingerprint"]==b["fingerprint"])


@router.get("/promotions/{pid}/latest")
def latest(pid:int,version:int=Query(gt=0),creator_ids:str=Query(pattern=r"^[0-9]{1,10}(,[0-9]{1,10}){0,19}$"),
           ctx=Depends(owner)):
    brief=get_brief(ctx,pid,version)
    rows=ctx[3].execute(text("""SELECT s.* FROM audience_demand_snapshots s JOIN audience_analysis_runs r
        ON r.id=s.run_id WHERE r.promotion_id=:p AND r.enterprise_id=:e AND r.brief_version=:v
        AND r.engine_version=:engine AND r.taxonomy_version=:taxonomy AND r.status IN ('completed','insufficient')
        AND r.actual_source IN ('monitoring','project') AND s.creator_id IN (SELECT value FROM json_each(:ids))
        AND s.run_id=(SELECT max(x.run_id) FROM audience_demand_snapshots x JOIN audience_analysis_runs y
        ON y.id=x.run_id WHERE x.creator_id=s.creator_id AND y.promotion_id=:p AND y.brief_version=:v
        AND y.enterprise_id=:e AND y.actual_source IN ('monitoring','project') AND y.status IN ('completed','insufficient'))"""),
        dict(p=pid,e=brief["enterprise_id"],v=version,ids=encode([int(x) for x in creator_ids.split(",")]),
             engine=rules.VERSION,taxonomy=rules.TAXONOMY)).mappings()
    output={}
    checked={}
    for row in rows:
        rid=row["run_id"]
        if rid not in checked:
            checked[rid]=fetch(ctx,rid)
        run=checked[rid]
        if run["status"]!="withheld":
            output[row["creator_id"]]=dict(snapshot(row),source=run["actual_source"])
    return output
