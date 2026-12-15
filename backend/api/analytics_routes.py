"""Read-only projections over the owner's current SQLite snapshot."""
import csv
import io
import json
from collections import Counter, defaultdict
from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response

from backend.api import demand_routes
from backend.api.enterprise_routes import owner, owned, now, decoded
from backend.api.campaign_routes import rows, one, effective

router = APIRouter(prefix="/api/enterprise/analytics", tags=["Enterprise analytics"])
REPORTS = {
    "overview": ("Enterprise overview", ["metrics", "promotions", "financials", "insights"]),
    "campaigns": ("Campaign performance", ["campaigns", "financials", "deliverables", "events"]),
    "creators": ("Creator comparison", ["candidates"]),
    "recommendations": ("AI recommendation analysis", ["runs", "candidates"]),
    "invitations": ("Invitations and collaborations", ["invitations", "deliverables"]),
}
NOTES = [
    "Dates are inclusive UTC. Campaigns use creation or activity dates. Invitations use sent or draft dates. Runs use start dates. Status is current.",
    "Acceptance = accepted / ever sent in selection. Delivery progress = approved / assigned items. No assigned items means zero progress, not finished work.",
    "Approval and revision rates count distinct submitted items approved or returned at least once. Completion = completed / selected campaigns.",
    "Campaign allocation reserves pending offers and accepted fixed fees outside cancelled collaborations. Commitments are not payments. No revenue or ROI data.",
    "Rank, eligibility and components are saved model outputs. Engagement component is not measured engagement. Simulated counters are not real Instagram reach.",
    "The data comes from enterprise-owned promotions, saved matches, campaign records, events and approved simulated observations. Missing fields are Not available.",
    "Offer and commitment columns use the filtered invitations. Allocation and unallocated amounts cover whole campaigns in their recorded currency.",
    "Confirmed payments, revenue and ROI are not available.",
]


def ratio(n, d):
    return round(100*n/d, 2) if d else None


def view(enterprise_id: int = Query(gt=0), promotion: int | None = Query(None, gt=0),
         campaign: int | None = Query(None, gt=0), creator: int | None = Query(None, gt=0),
         start: date | None = None, end: date | None = None,
         status: Literal["DRAFT","READY","ACTIVE","PAUSED","COMPLETED","CANCELLED"] | None = None,
         invitation: Literal["DRAFT","SENT","ACCEPTED","DECLINED","EXPIRED","CANCELLED"] | None = None,
         ctx=Depends(owner)):
    owned(ctx, enterprise_id)
    if start and end and start > end:
        raise HTTPException(422, "Start must be on or before end.")
    stamp = now()
    lo, hi = str(start or date.min), str(end or date.max)

    def within(value):
        return value and lo <= value[:10] <= hi

    def query(sql, **params):
        return rows(ctx, sql, e=enterprise_id, **params)

    business = one(ctx, "SELECT id,company_name FROM enterprises WHERE id=:e", e=enterprise_id)
    products = query("""SELECT p.id,p.product_name,p.status,p.created_at,b.version,b.campaign_budget
        FROM deals_promotions p JOIN promotion_brief_versions b ON b.promotion_id=p.id
        WHERE p.enterprise_id=:e AND b.version=(SELECT max(version) FROM promotion_brief_versions WHERE promotion_id=p.id)
        ORDER BY p.id""")
    plans = query("""SELECT id,name,promotion_id,brief_version,status,start_date,end_date,created_at,currency,budget_minor
        FROM campaigns WHERE enterprise_id=:e ORDER BY id DESC""")
    people = query("""SELECT DISTINCT x.sim_creator_id id,l.creator_handle handle FROM ai_match_results x
        JOIN ai_match_runs r ON r.id=x.run_id JOIN creator_promotion_listings l ON l.sim_creator_id=x.sim_creator_id
        WHERE r.enterprise_id=:e AND r.status='completed' ORDER BY handle""")
    options = dict(promotions=products, campaigns=[dict(id=p["id"],name=p["name"],promotion_id=p["promotion_id"]) for p in plans], creators=people)
    for key, choices in [(promotion,products),(campaign,plans),(creator,people)]:
        if key and not any(p["id"]==key for p in choices):
            raise HTTPException(404, "Selection unavailable.")

    scopes = {p["id"] for p in products if not promotion or p["id"]==promotion}
    plans = [p for p in plans if p["promotion_id"] in scopes and (not campaign or p["id"]==campaign)
             and (not status or p["status"]==status)]
    plan_ids = {p["id"] for p in plans}
    history = query("""SELECT v.id,v.campaign_id,v.invitation_id,v.deliverable_id,v.event,v.created_at
        FROM campaign_events v JOIN campaigns c ON c.id=v.campaign_id WHERE c.enterprise_id=:e
        AND substr(v.created_at,1,10) BETWEEN :lo AND :hi ORDER BY v.id DESC""",lo=lo,hi=hi)
    touched = {v["campaign_id"] for v in history}
    offers = query("""SELECT i.id,i.campaign_id,i.sim_creator_id,i.result_id,l.creator_handle,i.status,
        i.sent_at,i.created_at,i.deadline,i.fee_minor,i.assignment_id,a.status collaboration,a.agreed_fee,c.currency
        FROM campaign_invitations i JOIN campaigns c ON c.id=i.campaign_id
        JOIN creator_promotion_listings l ON l.sim_creator_id=i.sim_creator_id
        LEFT JOIN campaign_creator_assignments a ON a.id=i.assignment_id AND a.enterprise_id=c.enterprise_id
        WHERE c.enterprise_id=:e ORDER BY i.id DESC""")
    by_plan = defaultdict(list)
    for i in offers:
        i["status"] = effective(i)
        i["proposed_fee"] = i.pop("fee_minor") / 100
        by_plan[i["campaign_id"]].append(i)
    offers = [i for i in offers if i["campaign_id"] in plan_ids and within(i["sent_at"] or i["created_at"])
              and (not invitation or i["status"]==invitation) and (not creator or i["sim_creator_id"]==creator)]
    invited_plans = {i["campaign_id"] for i in offers}
    plans = [p for p in plans if p["id"] in invited_plans or
             (not (creator or invitation) and (within(p["created_at"]) or p["id"] in touched))]
    plan_ids = {p["id"] for p in plans}
    offer_ids = {i["id"] for i in offers}
    events = [v for v in history if v["campaign_id"] in plan_ids and
              (not v["invitation_id"] or not (creator or invitation) or v["invitation_id"] in offer_ids)]
    work = query("""SELECT d.id,i.id invitation_id,i.campaign_id,d.kind,d.status,d.due_date,d.updated_at,
        o.source,o.observed_at,o.likes,o.views,o.comments_count,
        (SELECT count(*) FROM campaign_events v WHERE v.deliverable_id=d.id
         AND v.event='DELIVERABLE_CHANGES_REQUESTED') revisions
        FROM campaign_deliverables d JOIN campaign_invitations i ON i.assignment_id=d.assignment_id
        JOIN campaigns c ON c.id=i.campaign_id LEFT JOIN campaign_observations o ON o.deliverable_id=d.id
        WHERE c.enterprise_id=:e ORDER BY d.id""")
    work = [d for d in work if d["invitation_id"] in offer_ids]
    tasks = defaultdict(list)
    for d in work:
        tasks[d["invitation_id"]].append(d)
    for i in offers:
        items = tasks[i["id"]]
        i.update(items=len(items), approved=sum(d["status"]=="APPROVED" for d in items))

    restrict = bool(campaign or status or invitation)
    briefs = {(p["promotion_id"],p["brief_version"]) for p in plans}
    if restrict:
        scopes &= {pid for pid,_ in briefs}
    runs = query("""SELECT id,promotion_id,brief_version,status,started_at,completed_at,actual_mode,
        actual_source,candidate_count,result_count,filters FROM ai_match_runs WHERE enterprise_id=:e
        AND substr(started_at,1,10) BETWEEN :lo AND :hi ORDER BY id DESC""", lo=lo,hi=hi)
    runs = [r for r in runs if r["promotion_id"] in scopes and
            (not restrict or (r["promotion_id"],r["brief_version"]) in briefs)]
    run_ids = {r["id"] for r in runs}
    candidates = query("""SELECT x.id,x.run_id,r.promotion_id,x.rank,x.sim_creator_id,x.candidate_source,
        x.external_id,json_extract(x.display,'$.name') name,json_extract(x.display,'$.instagram_handle') handle,
        json_extract(x.display,'$.content_niche') niche,json_extract(x.display,'$.engagement_rate') engagement_rate,
        json_extract(x.display,'$.followers') followers,x.match_score,x.components,x.assignment_eligible,
        x.eligibility_reason,x.created_at,l.available_for_promo available
        FROM ai_match_results x JOIN ai_match_runs r ON r.id=x.run_id
        LEFT JOIN creator_promotion_listings l ON l.sim_creator_id=x.sim_creator_id
        WHERE r.enterprise_id=:e AND r.status='completed' AND (:p IS NULL OR r.promotion_id=:p)
        AND (:cid IS NULL OR x.sim_creator_id=:cid) AND substr(r.started_at,1,10) BETWEEN :lo AND :hi
        ORDER BY x.run_id DESC,x.rank""",p=promotion,cid=creator,lo=lo,hi=hi)
    outcomes = defaultdict(list)
    for i in offers:
        outcomes[i["result_id"]].append(i)
    candidates = [x for x in candidates if x["run_id"] in run_ids and (not invitation or x["id"] in outcomes)]
    per_run = defaultdict(list)
    for x in candidates:
        group = outcomes[x["id"]]
        per_run[x["run_id"]].append(x)
        x.update(components=json.loads(x["components"]),
                 invitations=", ".join(i["status"] for i in group) or None,
                 collaborations=", ".join(i["collaboration"] for i in group if i["collaboration"]) or None,
                 approved=sum(i["approved"] for i in group),items=sum(i["items"] for i in group))
    if creator or invitation:
        runs = [r for r in runs if per_run[r["id"]]]
    for r in runs:
        matches = per_run[r["id"]]
        r.update(selected=len(matches), eligible=sum(x["assignment_eligible"] for x in matches))
    relevant = {r["promotion_id"] for r in runs} | {p["promotion_id"] for p in plans}
    products = [p for p in products if p["id"] in scopes and (p["id"] in relevant or
                (not restrict and not creator and within(p["created_at"])))]
    for p in products:
        p["recommendations"] = sum(r["selected"] for r in runs if r["promotion_id"]==p["id"])

    # Only pending offers reserve a fee. A creator already invited from a
    # different run of this promotion must not trigger a repeat suggestion.
    invited = {(p["promotion_id"], i["sim_creator_id"]) for p in plans for i in by_plan[p["id"]] if i["sent_at"]}
    money = []
    insights = []

    def note(title, evidence, why, action):
        insights.append(dict(title=title,evidence=evidence,why=why,action=action))

    today = date.fromisoformat(stamp[:10])
    for p in plans:
        selected = [i for i in offers if i["campaign_id"]==p["id"]]
        group = by_plan[p["id"]]
        reserved = sum(i["proposed_fee"] for i in group if i["status"]=="SENT")
        committed = sum(i["agreed_fee"] for i in group if i["agreed_fee"] is not None and i["collaboration"] in
                        ("active","accepted","completed"))
        budget = p.pop("budget_minor") / 100
        proposed = sum(i["proposed_fee"] for i in selected if i["sent_at"])
        accepted = [i for i in selected if i["collaboration"] in ("accepted","active","completed")]
        fixed = sum(i["agreed_fee"] for i in accepted if i["agreed_fee"] is not None)
        approved = sum(i["approved"] for i in selected)
        total = sum(i["items"] for i in selected)
        p.update(sent=sum(bool(i["sent_at"]) for i in selected),accepted=len([i for i in selected if i["assignment_id"]]),
                 approved=approved,items=total,progress=ratio(approved,total) or 0)
        money.append(dict(campaign=p["name"],campaign_id=p["id"],currency=p["currency"],budget=budget,
                          proposed=round(proposed,2),committed=round(fixed,2),reserved_all=round(reserved,2),
                          allocated_all=round(reserved+committed,2),unallocated=round(budget-reserved-committed,2),
                          commitment_per_approved=round(fixed/approved,2) if approved and accepted else None))
        if p["status"] in ("READY","ACTIVE","PAUSED"):
            if not any(i["assignment_id"] for i in group):
                note("No assignment",p["name"],"No creator has accepted.","Review outstanding offers before inviting again.")
            if 0 <= (date.fromisoformat(p["end_date"])-today).days <= 7:
                note("Deadline within seven days",p["name"]+" · "+p["end_date"],"Delivery time is limited.","Check outstanding items.")
    for i in offers:
        if i["status"]=="SENT":
            note("Awaiting creator response",f"#{i['id']} · {i['creator_handle']} · {i['deadline']}",
                 "No assignment exists until acceptance.","Check the response deadline in Campaign Manager.")
    for d in work:
        if d["status"] in ("SUBMITTED","RESUBMITTED"):
            note("Review pending",f"Deliverable #{d['id']}","Approval is outstanding.","Review the submitted reference.")
        if d["revisions"]>=2:
            note("Repeated revisions",f"Deliverable #{d['id']} · {d['revisions']} requests","Work has been returned twice or more.","Clarify the brief.")
    for r in runs:
        if r["selected"] and not r["eligible"] and not (creator or invitation):
            note("No eligible matches",f"Run #{r['id']}","No saved candidate met the invitation checks.","Review the brief and available creator connections.")
        for x in per_run[r["id"]]:
            if x["rank"]<=10 and x["assignment_eligible"] and (x["promotion_id"],x["sim_creator_id"]) not in invited and not invitation:
                note("Top-ten match without a selected offer",f"Run #{r['id']} · rank {x['rank']} · {x['name']}",
                     "Eligibility was recorded at inference.","Check current availability and other offers before inviting.")
    counts = Counter(i["status"] for i in offers)
    sent = sum(bool(i["sent_at"]) for i in offers)
    approved = sum(d["status"]=="APPROVED" for d in work)
    submitted = sum(d["status"]!="PENDING" for d in work)
    completed = sum(p["status"]=="COMPLETED" for p in plans)
    metrics = dict(promotions=len(products),campaigns=len(plans),active=sum(p["status"]=="ACTIVE" for p in plans),
                   completed=completed,completion_rate=ratio(completed,len(plans)),sent=sent,pending=counts["SENT"],
                   accepted=counts["ACCEPTED"],declined=counts["DECLINED"],acceptance_rate=ratio(counts["ACCEPTED"],sent),
                   collaborations=sum(i["collaboration"] in ("accepted","active") for i in offers),
                   pending_items=sum(d["status"] in ("PENDING","CHANGES_REQUESTED") for d in work),
                   submitted=sum(d["status"] in ("SUBMITTED","RESUBMITTED") for d in work),approved=approved,
                   approval_rate=ratio(approved,submitted),revision_rate=ratio(sum(d["revisions"]>0 for d in work),submitted),
                   progress=ratio(approved,len(work)) if work else (0 if plans else None),
                   runs=len(runs),results=len(candidates),eligible=sum(x["assignment_eligible"] for x in candidates))
    demand = []
    for r in query("""SELECT * FROM audience_analysis_runs WHERE enterprise_id=:e AND status='completed'
            AND substr(started_at,1,10) BETWEEN :lo AND :hi ORDER BY id DESC""", lo=lo,hi=hi):
        if r["promotion_id"] not in {p["id"] for p in products} or (restrict and (r["promotion_id"],r["brief_version"]) not in briefs):
            continue
        if demand_routes.safe(ctx,r)["status"]=="completed":
            demand.extend(query("""SELECT run_id,promotion_id,creator_id,indicator,created_at FROM audience_demand_snapshots
                WHERE enterprise_id=:e AND run_id=:rid AND creator_id=:cid AND indicator IS NOT NULL""",rid=r["id"],cid=creator or 0))
    return dict(enterprise=business,generated=stamp,options=options,notes=NOTES,
                filters=dict(promotion=promotion,campaign=campaign,creator=creator,status=status,invitation=invitation,start=start,end=end),
                promotions=products,campaigns=plans,invitations=offers,deliverables=work,events=events,runs=runs,
                candidates=candidates,financials=money,metrics=metrics,insights=insights,demand=demand)


@router.get("")
def analytics(data=Depends(view)):
    return data


@router.get("/results/{result_id}")
def evidence(result_id: int, enterprise_id: int, ctx=Depends(owner)):
    owned(ctx, enterprise_id)
    return decoded(one(ctx, """SELECT x.* FROM ai_match_results x JOIN ai_match_runs r
        ON x.run_id=r.id WHERE r.enterprise_id=:e AND r.status='completed' AND x.id=:id""",
        e=enterprise_id,id=result_id))


def cell(value):
    if value is None or value=="":
        return "Not available"
    if isinstance(value,dict):
        return json.dumps(value,ensure_ascii=False,default=str)
    if isinstance(value,str) and (value.strip().lstrip("\ufeff").lstrip().startswith(("=","+","-","@","＝","＋","－","＠")) or value.startswith(("\r","\n","\t"))):
        return "'"+value
    return value


@router.get("/reports/{kind}")
def report(kind: Literal["overview","campaigns","creators","recommendations","invitations"],
           selection: str = Query("",max_length=130,pattern=r"^(?:[0-9]+(?:,[0-9]+){0,5})?$"),
           output: Literal["csv","print"]="csv",data=Depends(view)):
    title, sections = REPORTS[kind]
    records = [["DealSense AI", title],["Enterprise",data["enterprise"]["company_name"]],
               ["Enterprise ID",data["enterprise"]["id"]],["Generated UTC",data["generated"]],["Filters",data["filters"]],["Selected result IDs",selection or "All"]]
    records.extend(["Definition",note] for note in NOTES)
    for section in sections:
        items = data[section]
        if section=="metrics":
            items=[dict(metric=k,value=v) for k,v in items.items()]
        if section=="candidates" and selection:
            wanted = set(map(int,selection.split(",")))
            items = [x for x in items if x["id"] in wanted]
            if len(items)!=len(wanted):
                raise HTTPException(404,"Selection unavailable.")
        records.append([section.upper()])
        if not items:
            records.append(["Not available"])
            continue
        records.append(list(items[0]))
        records.extend(list(x.values()) for x in items)
    if output=="print":
        return {"title":title,"rows":records}
    buf=io.StringIO(newline="")
    writer=csv.writer(buf)
    for record in records:
        writer.writerow([cell(v) for v in record])
    return Response("\ufeff"+buf.getvalue(), media_type="text/csv",
                    headers={"Cache-Control":"no-store","Content-Disposition":f'attachment; filename="dealsense-{kind}.csv"'})
