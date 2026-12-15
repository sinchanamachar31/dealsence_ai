"""Session-scoped campaign workflows. actor locks sim then core for each write."""
import json
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import AwareDatetime, Field, HttpUrl
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from backend.api.enterprise_routes import Input, actor, commit, get_brief, listing, live, now, owned, owner

router = APIRouter(prefix="/api/enterprise/campaigns", tags=["Campaigns"])
NEXT = {"DRAFT": ["READY", "CANCELLED"], "READY": ["ACTIVE", "CANCELLED"],
        "ACTIVE": ["PAUSED", "COMPLETED", "CANCELLED"], "PAUSED": ["ACTIVE", "CANCELLED"]}
OPEN = ("DRAFT", "SENT")


class Task(Input):
    kind: Literal["post", "reel", "story", "other"]
    description: str = Field(min_length=1, max_length=500)
    due_date: date


class Campaign(Input):
    promotion_id: int
    brief_version: int
    name: str = Field(min_length=1, max_length=120)
    objective: str = Field(min_length=1, max_length=1000)
    requirements: str = Field(min_length=1, max_length=1000)
    start_date: date
    end_date: date
    currency: Literal["INR", "USD", "EUR"]
    budget: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    deliverables: list[Task] = Field(min_length=1, max_length=20)


class Offer(Input):
    result_id: int
    fee: Decimal = Field(ge=0, max_digits=12, decimal_places=2)
    terms: str = Field(min_length=1, max_length=1500)
    deadline: AwareDatetime
    deliverables: list[Task] = Field(min_length=1, max_length=20)


class Submission(Input):
    reference: HttpUrl | None = None
    content_id: int | None = Field(default=None, gt=0)


class Review(Input):
    status: Literal["CHANGES_REQUESTED", "APPROVED", "REJECTED"]
    feedback: str = Field(min_length=1, max_length=1500)


def require(ok, message="Invalid transition.", code=409):
    if not ok:
        raise HTTPException(code, message)


def execute(ctx, sql, **params):
    try:
        return ctx[3].execute(text(sql), params)
    except IntegrityError:
        ctx[3].rollback()
        raise HTTPException(409, "Duplicate or conflicting record.") from None


def rows(ctx, sql, **params):
    return [dict(x) for x in execute(ctx, sql, **params).mappings()]


def one(ctx, sql, **params):
    items = rows(ctx, sql, **params)
    require(len(items) == 1, "Record unavailable.", 404)
    return items[0]


def add(ctx, table, **fields):
    # Identifiers are internal constants, all request values are bound.
    columns = ",".join(fields)
    values = ",".join(":" + key for key in fields)
    return execute(ctx, f"INSERT INTO {table} ({columns}) VALUES ({values})", **fields).lastrowid


def finish(ctx, key):
    commit(ctx[3])
    return {"id": key}


def business(ctx, cid):
    c = one(ctx, "SELECT * FROM campaigns WHERE id=:id", id=cid)
    owned(ctx, c["enterprise_id"])
    return c


def creator(ctx):
    require(ctx[0]["role"] == "creator", "Sign in with a creator account.", 403)
    return ctx


def bound(ctx, i):
    if ctx[0]["account_id"] != i["creator_account_id"] or not i["sent_at"]:
        return False
    link = live(ctx, i["sim_creator_id"])
    return link and link["id"] == i["link_id"] and link["core_account_id"] == i["creator_account_id"]


def invitation(ctx, iid):
    i = one(ctx, "SELECT * FROM campaign_invitations WHERE id=:id", id=iid)
    if ctx[0]["role"] == "creator":
        require(bound(ctx, i), "Creator connection required.", 403)
    else:
        owner(ctx)
        business(ctx, i["campaign_id"])
    return i


def log(ctx, cid, event, i=None, task=None, detail=None, recipients=()):
    stamp = now()
    execute(ctx, "UPDATE campaigns SET updated_at=:t WHERE id=:c", t=stamp, c=cid)
    eid = add(ctx, "campaign_events", campaign_id=cid, invitation_id=i and i["id"],
              actor_id=ctx[0]["account_id"], deliverable_id=task, event=event, detail=detail, created_at=stamp)
    if i and i["sent_at"]:
        if ctx[0]["role"] == "creator":
            recipient = one(ctx, """SELECT o.account_id FROM enterprise_owners o
                JOIN campaigns c ON c.enterprise_id=o.enterprise_id WHERE c.id=:c""", c=cid)["account_id"]
        else:
            recipient = i["creator_account_id"]
        recipients = [(recipient, i["id"])]
    for account, iid in recipients:
        add(ctx, "campaign_notifications", event_id=eid, invitation_id=iid, recipient=account)


def effective(i):
    return "EXPIRED" if i["status"] in OPEN and i["deadline"] <= now() else i["status"]


def set_invite(ctx, i, status, aid=None):
    stamp = now()
    if status == "SENT":
        i["sent_at"] = stamp
    execute(ctx, """UPDATE campaign_invitations SET status=:s, updated_at=:t,
        sent_at=:sent,assignment_id=:a WHERE id=:id""", s=status, t=stamp, sent=i["sent_at"], a=aid, id=i["id"])
    log(ctx, i["campaign_id"], "INVITATION_" + status, i)


def expire(ctx, cid):
    for i in rows(ctx, """SELECT * FROM campaign_invitations WHERE campaign_id=:c
            AND status IN ('DRAFT','SENT') AND deadline<=:t""", c=cid, t=now()):
        set_invite(ctx, i, "EXPIRED")


def encode(tasks, c):
    data = [task.model_dump(mode="json") for task in tasks]
    require(all(c["start_date"] <= x["due_date"] <= c["end_date"] for x in data),
            "Due dates must fall within the campaign.", 422)
    return json.dumps(data)


@router.post("")
def create(payload: Campaign, ctx=Depends(owner)):
    b = get_brief(ctx, payload.promotion_id)
    require(b["version"] == payload.brief_version and b["status"] == "active", "Use the current active brief.")
    fields = payload.model_dump(mode="json", exclude={"budget", "deliverables"})
    require(fields["end_date"] >= max(now()[:10], fields["start_date"]), "Check campaign dates.", 422)
    cid = add(ctx, "campaigns", **fields, budget_minor=int(payload.budget * 100), enterprise_id=b["enterprise_id"],
              deliverables=encode(payload.deliverables, fields), status="DRAFT", created_at=now(), updated_at=now())
    log(ctx, cid, "CAMPAIGN_DRAFT")
    return finish(ctx, cid)


def shortlist(ctx, c):
    if c["status"] not in ("READY", "ACTIVE") or c["end_date"] < now()[:10]:
        return []
    results = rows(ctx, """SELECT x.id result_id,x.sim_creator_id,x.rank,x.match_score,x.run_id,l.creator_handle,
        b.commission_pct,b.ends_at FROM ai_match_results x JOIN ai_match_runs r ON r.id=x.run_id
        JOIN creator_promotion_listings l ON l.sim_creator_id=x.sim_creator_id
        JOIN deals_promotions p ON p.id=r.promotion_id
        JOIN promotion_brief_versions b ON b.promotion_id=p.id AND b.version=r.brief_version
        WHERE r.enterprise_id=:e AND p.enterprise_id=:e AND p.id=:p AND r.brief_version=:v
        AND b.version=(SELECT max(version) FROM promotion_brief_versions WHERE promotion_id=p.id)
        AND r.status='completed' AND x.candidate_source='instagram_backend'
        AND x.external_id=CAST(l.sim_creator_id AS TEXT) AND p.status='active'
        AND l.available_for_promo=1 AND l.promotion_status='available'
        AND l.enterprise_id IS NULL AND l.promotion_id IS NULL AND l.audience_demand_score>=b.min_demand_score
        ORDER BY r.id DESC,x.rank""", e=c["enterprise_id"], p=c["promotion_id"], v=c["brief_version"])
    valid = []
    for x in results:
        link = live(ctx, x["sim_creator_id"])
        if link and link["handle"] == x["creator_handle"] and (
                not x["ends_at"] or datetime.fromisoformat(x["ends_at"]) > datetime.now(timezone.utc)):
            valid.append(x)
    return valid


def eligible(ctx, c, rid, fee, skip=0):
    x = next((x for x in shortlist(ctx, c) if x["result_id"] == rid), None)
    require(x, "Requires a current, eligible simulated creator and open campaign.")
    reserved = one(ctx, """SELECT coalesce(sum(fee_minor),0) total FROM campaign_invitations
        WHERE campaign_id=:c AND id<>:skip AND (status='ACCEPTED' OR (status='SENT' AND deadline>:t))""",
        c=c["id"], skip=skip, t=now())
    require(reserved["total"] + fee <= c["budget_minor"], "Insufficient campaign budget.")
    return x, live(ctx, x["sim_creator_id"])


@router.post("/{cid}/invitations")
def draft(cid: int, payload: Offer, ctx=Depends(owner)):
    c = business(ctx, cid)
    expire(ctx, cid)
    deadline = payload.deadline.astimezone(timezone.utc).isoformat()
    require(now() < deadline and deadline[:10] <= c["end_date"] and
            all(deadline[:10] <= str(task.due_date) for task in payload.deliverables),
            "Response deadline must be in the future and no later than delivery.", 422)
    fee = int(payload.fee * 100)
    x, link = eligible(ctx, c, payload.result_id, fee)
    iid = add(ctx, "campaign_invitations", campaign_id=cid, result_id=payload.result_id,
              sim_creator_id=x["sim_creator_id"], creator_account_id=link["core_account_id"], link_id=link["id"],
              terms=payload.terms, fee_minor=fee, deliverables=encode(payload.deliverables, c), deadline=deadline,
              created_at=now(), updated_at=now(), status="DRAFT")
    log(ctx, cid, "INVITATION_DRAFT", {"id": iid, "sent_at": None})
    return finish(ctx, iid)


def assignment(ctx, i, state):
    aid = i["assignment_id"]
    if state != "accepted":
        execute(ctx, "UPDATE campaign_creator_assignments SET status=:s,updated_at=:t WHERE id=:id",
            s=state, t=now(), id=aid)
    item = listing(ctx[3], i["sim_creator_id"])
    if state in ("completed", "cancelled"):
        item.available_for_promo = True
        item.promotion_status = "available"
        item.enterprise_id = item.promotion_id = None
    else:
        item.promotion_status = state
    label = {"accepted": "CONFIRMED", "active": "IN_PROGRESS"}.get(state, state.upper())
    log(ctx, i["campaign_id"], "ASSIGNMENT_" + label, i, detail=str(aid))


@router.post("/invitations/{iid}/{action}")
def decide(iid: int, action: Literal["send", "cancel", "accept", "decline"], ctx=Depends(actor)):
    if action in ("send", "cancel"):
        owner(ctx)
    else:
        creator(ctx)
    i = invitation(ctx, iid)
    c = one(ctx, "SELECT * FROM campaigns WHERE id=:c", c=i["campaign_id"])
    target = dict(send="SENT", cancel="CANCELLED", accept="ACCEPTED", decline="DECLINED")[action]
    if effective(i) == target:
        return {"id": iid}
    require(effective(i) in (OPEN if action == "cancel" else ("DRAFT",) if action == "send" else ("SENT",)),
            "Invitation is no longer open.")
    aid = None
    if action in ("send", "accept"):
        x, link = eligible(ctx, c, i["result_id"], i["fee_minor"], iid)
        require(link["id"] == i["link_id"] and link["core_account_id"] == i["creator_account_id"],
                "Creator connection changed.")
    if action == "accept":
        fee = i["fee_minor"] / 100
        stamp = now()
        aid = add(ctx, "campaign_creator_assignments", enterprise_id=c["enterprise_id"],
                  promotion_id=c["promotion_id"], brief_version=c["brief_version"], creator_source="instagram_backend",
                  creator_source_id=str(i["sim_creator_id"]), sim_creator_id=i["sim_creator_id"], link_id=i["link_id"],
                  status="accepted", proposed_fee=fee, agreed_fee=fee, commission_pct=x["commission_pct"],
                  created_at=stamp, updated_at=stamp, accepted_at=stamp)
        item = listing(ctx[3], i["sim_creator_id"])
        item.available_for_promo = False
        item.enterprise_id, item.promotion_id = c["enterprise_id"], c["promotion_id"]
        for task in json.loads(i["deliverables"]):
            add(ctx, "campaign_deliverables", assignment_id=aid, **task, status="PENDING", updated_at=stamp)
    set_invite(ctx, i, target, aid)
    if aid:
        i["assignment_id"] = aid
        assignment(ctx, i, "accepted")
        if c["status"] == "ACTIVE":
            assignment(ctx, i, "active")
    return finish(ctx, iid)


def tasks(ctx, aid):
    return rows(ctx, """SELECT d.*,o.observed_at,o.posted_at,o.likes,o.views,o.comments_count,o.source
        FROM campaign_deliverables d LEFT JOIN campaign_observations o ON o.deliverable_id=d.id
        WHERE d.assignment_id=:a ORDER BY d.id""", a=aid)


@router.post("/{cid}/state/{state}")
def change(cid: int, state: str, ctx=Depends(owner)):
    c = business(ctx, cid)
    if state == c["status"]:
        return {"id": cid}
    require(state in NEXT.get(c["status"], []))
    if state == "ACTIVE":
        require(c["start_date"] <= now()[:10] <= c["end_date"], "Outside campaign dates.")
    expire(ctx, cid)
    invites = rows(ctx, "SELECT * FROM campaign_invitations WHERE campaign_id=:c", c=cid)
    accepted = [i for i in invites if i["assignment_id"]]
    if state == "COMPLETED":
        require(accepted and all(d["status"] == "APPROVED" for i in accepted for d in tasks(ctx, i["assignment_id"])),
                "Complete all assigned deliverables first.")
    for i in accepted:
        if state in ("CANCELLED", "COMPLETED") or (state == "ACTIVE" and c["status"] == "READY"):
            assignment(ctx, i, state.lower())
    if state in ("CANCELLED", "COMPLETED"):
        for i in invites:
            if i["status"] in OPEN:
                set_invite(ctx, i, "CANCELLED")
    execute(ctx, "UPDATE campaigns SET status=:s WHERE id=:c", s=state, c=cid)
    log(ctx, cid, "CAMPAIGN_" + state, recipients=[
        (i["creator_account_id"], i["id"]) for i in invites if i["status"] in ("SENT", "ACCEPTED")])
    return finish(ctx, cid)


def work(ctx, did):
    d = one(ctx, """SELECT d.*,i.id iid FROM campaign_deliverables d
        JOIN campaign_invitations i ON i.assignment_id=d.assignment_id WHERE d.id=:id""", id=did)
    i = invitation(ctx, d["iid"])
    c = one(ctx, "SELECT * FROM campaigns WHERE id=:id", id=i["campaign_id"])
    require(c["status"] == "ACTIVE", "Campaign must be active.")
    return d, i, c


def content(ctx, c, i, d, key):
    post = ctx[1].execute(text("""SELECT id,media_type,posted_at,likes,views,comments_count
        FROM sim_content WHERE id=:id AND creator_id=:creator"""),
        dict(id=key, creator=i["sim_creator_id"])).mappings().first()
    require(post and (d["kind"] == post["media_type"] or d["kind"] == "other")
            and c["start_date"] <= str(post["posted_at"])[:10] <= min(c["end_date"], now()[:10]),
            "Select your own simulated content of the requested type within campaign dates.", 422)
    return post


@router.post("/deliverables/{did}/submit")
def submit(did: int, payload: Submission, ctx=Depends(actor)):
    creator(ctx)
    d, i, c = work(ctx, did)
    require(d["status"] in ("PENDING", "CHANGES_REQUESTED"))
    ref, key = payload.reference, payload.content_id
    require(bool(ref) != bool(key), "Supply one reference.", 422)
    if key:
        content(ctx, c, i, d, key)
    else:
        require(ref.scheme == "https" and not (ref.username or ref.password or ref.query or ref.fragment),
                "Use a public HTTPS reference without credentials or query parameters.", 422)
    status = "SUBMITTED" if d["status"] == "PENDING" else "RESUBMITTED"
    execute(ctx, """UPDATE campaign_deliverables SET reference=:ref,content_id=:key,status=:s,updated_at=:t
        WHERE id=:id""", ref=str(ref) if ref else None, key=key, s=status, t=now(), id=did)
    log(ctx, c["id"], "DELIVERABLE_" + status, i, did, str(ref) if ref else f"Simulated #{key}")
    return finish(ctx, did)


@router.post("/deliverables/{did}/review")
def review(did: int, payload: Review, ctx=Depends(owner)):
    d, i, c = work(ctx, did)
    require(d["status"] in ("SUBMITTED", "RESUBMITTED"))
    if payload.status == "APPROVED" and d["content_id"]:
        post = content(ctx, c, i, d, d["content_id"])
        add(ctx, "campaign_observations", deliverable_id=did, content_id=post["id"], observed_at=now(),
            source="sim_content", posted_at=post["posted_at"], likes=post["likes"],
            views=post["views"], comments_count=post["comments_count"])
    execute(ctx, """UPDATE campaign_deliverables SET status=:s,feedback=:feedback,updated_at=:t
        WHERE id=:id""", s=payload.status, feedback=payload.feedback, t=now(), id=did)
    log(ctx, c["id"], "DELIVERABLE_" + payload.status, i, did, payload.feedback)
    return finish(ctx, did)


def decorate(ctx, i):
    i["status"] = effective(i)
    i["deliverables"] = json.loads(i["deliverables"])
    i["tasks"] = tasks(ctx, i["assignment_id"]) if i["assignment_id"] else []
    state = i.pop("contract")
    i["assignment"] = {"accepted": "CONFIRMED", "active": "IN_PROGRESS", "completed": "COMPLETED",
                       "cancelled": "CANCELLED"}.get(state)
    if state == "active" and all(d["status"] in ("SUBMITTED", "RESUBMITTED", "APPROVED") for d in i["tasks"]):
        i["assignment"] = "SUBMITTED"
    for key in ("creator_account_id", "link_id"):
        i.pop(key)
    return i


INVITES = """SELECT i.*,a.status contract,l.creator_handle,c.name,c.currency,c.objective,c.requirements,
    c.start_date,c.end_date,c.status campaign_status,b.product_name,b.commission_pct,e.company_name
    FROM campaign_invitations i JOIN campaigns c ON c.id=i.campaign_id
    JOIN enterprises e ON e.id=c.enterprise_id JOIN promotion_brief_versions b
    ON b.promotion_id=c.promotion_id AND b.version=c.brief_version
    JOIN creator_promotion_listings l ON l.sim_creator_id=i.sim_creator_id
    LEFT JOIN campaign_creator_assignments a ON a.id=i.assignment_id """
EVENTS = "SELECT id,invitation_id,deliverable_id,event,detail,created_at FROM campaign_events "
NOTICES = """SELECT n.id,n.read_at,e.event,e.created_at,e.campaign_id,n.invitation_id,c.name,c.enterprise_id
    FROM campaign_notifications n JOIN campaign_events e ON e.id=n.event_id
    JOIN campaigns c ON c.id=e.campaign_id WHERE n.recipient=:user """


def notices(ctx, ids=None, enterprise=None):
    return [n for n in rows(ctx, NOTICES + "ORDER BY n.id DESC", user=ctx[0]["account_id"])
            if (n["invitation_id"] in ids if ids is not None else n["enterprise_id"] == enterprise)]


@router.post("/notifications/{nid}/read")
def read(nid: int, ctx=Depends(actor)):
    n = one(ctx, NOTICES + "AND n.id=:id", user=ctx[0]["account_id"], id=nid)
    invitation(ctx, n["invitation_id"])
    execute(ctx, "UPDATE campaign_notifications SET read_at=coalesce(read_at,:t) WHERE id=:id", id=nid, t=now())
    return finish(ctx, nid)


@router.get("/inbox")
def inbox(ctx=Depends(actor)):
    creator(ctx)
    items = []
    for i in rows(ctx, INVITES + "WHERE i.creator_account_id=:user AND i.sent_at IS NOT NULL ORDER BY i.id DESC",
                  user=ctx[0]["account_id"]):
        if bound(ctx, i):
            i["events"] = rows(ctx, EVENTS + """WHERE campaign_id=:cid AND created_at>=:sent
                AND (invitation_id=:id OR invitation_id IS NULL) ORDER BY id DESC""",
                cid=i["campaign_id"], sent=i["sent_at"], id=i["id"])
            items.append(decorate(ctx, i))
    from backend.services.monitoring import live_links
    profiles = []
    for link in ctx[1].execute(live_links(ctx[2].monitoring).where(
            ctx[2].schema.links.c.core_account_id == ctx[0]["account_id"])).mappings():
        item = listing(ctx[3], link["creator_id"])
        profiles.append(dict(handle=link["handle"], creator_id=link["creator_id"],
                             listed=bool(item and item.creator_handle == link["handle"])))
    return dict(profiles=profiles, invitations=items, notifications=notices(ctx, {i["id"] for i in items}))


def metrics(items):
    sent = sum(bool(i["sent_at"]) for i in items)
    accepted = sum(i["status"] == "ACCEPTED" for i in items)
    duties = [d for i in items for d in i["tasks"]]
    approved = sum(d["status"] == "APPROVED" for d in duties)
    return dict(sent=sent, accepted=accepted, acceptance=round(100 * accepted / sent, 2) if sent else None,
                confirmed=sum(bool(i["assignment_id"]) for i in items),
                pending=sum(d["status"] in ("PENDING", "CHANGES_REQUESTED") for d in duties),
                submitted=sum(d["status"] in ("SUBMITTED", "RESUBMITTED") for d in duties),
                approved=approved, total=len(duties), completion=round(100 * approved / len(duties), 2) if duties else None)


@router.get("")
def dashboard(enterprise_id: int, ctx=Depends(owner)):
    owned(ctx, enterprise_id)
    campaigns = rows(ctx, """SELECT c.*,b.product_name,b.category,b.commission_pct FROM campaigns c
        JOIN promotion_brief_versions b ON b.promotion_id=c.promotion_id AND b.version=c.brief_version
        WHERE c.enterprise_id=:e ORDER BY c.id DESC""", e=enterprise_id)
    items = []
    for c in campaigns:
        c["deliverables"] = json.loads(c["deliverables"])
        c["next"] = NEXT.get(c["status"], [])
        c["invitations"] = [decorate(ctx, i) for i in rows(ctx, INVITES +
                            "WHERE c.id=:id ORDER BY i.id DESC", id=c["id"])]
        blocked = {i["sim_creator_id"] for i in c["invitations"] if i["status"] in (*OPEN, "ACCEPTED")}
        c["eligible"] = [x for x in shortlist(ctx, c) if x["sim_creator_id"] not in blocked]
        c["metrics"] = metrics(c["invitations"])
        c["events"] = rows(ctx, EVENTS + "WHERE campaign_id=:c ORDER BY id DESC", c=c["id"])
        items.extend(c["invitations"])
    return dict(campaigns=campaigns, notifications=notices(ctx, enterprise=enterprise_id),
                metrics=metrics(items), active=sum(c["status"] == "ACTIVE" for c in campaigns))
