"""Public marketplace projections and authenticated, tenant-scoped campaign operations."""
import json
from contextlib import contextmanager
from backend.services import saved_matches as saved
from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field, AwareDatetime, model_validator
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.api.audience_accounts import runtime_for
from backend.database.core_db import get_core_db
from backend.database.sim_db import get_sim_db
from backend.models.core_models import CreatorPromotionListing, DealPromotion, Enterprise
from backend.models.sim_models import SimCreator
from backend.services import audience_auth as auth, monitoring

router = APIRouter(prefix="/api/enterprise", tags=["Enterprise & Promotions"])


def now():
    return datetime.now(timezone.utc).isoformat()


def actor(request: Request, response: Response, core: Session = Depends(get_core_db)):
    runtime = runtime_for(request)
    response.headers["Cache-Control"] = "no-store"
    write = request.method != "GET"
    # Hold the identity/eligibility snapshot until the single core commit completes.
    with runtime.transaction(write=write) as sim:
        if not write:
            sim.exec_driver_sql("BEGIN")
        session = auth.require_session(sim, request, runtime, "core", write=write)
        core.execute(text("BEGIN IMMEDIATE" if write else "BEGIN"))
        yield session, sim, runtime, core


def owner(context=Depends(actor)):
    session, _, _, _ = context
    if session["role"] != "enterprise":
        raise HTTPException(403, "Enterprise account required.")
    return context


def owned(context, enterprise_id):
    session, _, _, core = context
    if not core.scalar(text("SELECT 1 FROM enterprise_owners WHERE enterprise_id=:e AND account_id=:a"),
                       {"e": enterprise_id, "a": session["account_id"]}):
        raise HTTPException(403, "Enterprise access denied.")


def commit(core):
    try:
        core.commit()
    except IntegrityError:
        core.rollback()
        raise HTTPException(409, "Conflicting campaign update.") from None


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, allow_inf_nan=False)


class EnterpriseCreate(Input):
    company_name: str = Field(min_length=1, max_length=120)
    industry: str = Field(min_length=1, max_length=80)
    target_categories: str = Field(default="", max_length=255)
    monthly_budget: float = Field(default=50000, ge=0)
    contact_email: str | None = Field(default=None, max_length=150)


class PromotionCreate(Input):
    enterprise_id: int = Field(gt=0)
    title: str = Field(min_length=1, max_length=180)
    product_name: str = Field(min_length=1, max_length=180)
    category: str = Field(min_length=1, max_length=80)
    compensation_model: str = Field(default="hybrid", min_length=1, max_length=40)
    flat_fee: float = Field(default=2500, ge=0)
    commission_pct: float = Field(default=12, ge=0, le=100)
    min_demand_score: float = Field(default=0, ge=0, le=100)
    status: str = Field(default="active", min_length=1, max_length=30)
    product_description: str | None = None
    product_keywords: list[str] | None = None
    campaign_objective: str | None = None
    campaign_budget: float | None = Field(default=None, ge=0)
    target_audience: dict | None = None
    target_locations: list[str] | None = None
    preferred_creator_niches: list[str] | None = None
    starts_at: AwareDatetime | None = None
    ends_at: AwareDatetime | None = None

    @model_validator(mode="after")
    def dates(self):
        if self.starts_at and self.ends_at and self.ends_at <= self.starts_at:
            raise ValueError("End must follow start")
        return self


class Proposal(Input):
    brief_version: int | None = Field(default=None,gt=0)
    enterprise_id: int
    promotion_id: int
    creator_source: Literal["instagram_backend"] = "instagram_backend"
    promotion_status: Literal["assigned", "proposed"] = "proposed"
    proposed_fee: float | None = Field(default=None, ge=0)
    agreed_fee: float | None = Field(default=None, ge=0)  # legacy UI offer, never accepted automatically


class Transition(Input):
    status: Literal["accepted", "rejected", "active", "completed", "cancelled"]


@router.get("/enterprises")
def enterprises(context=Depends(owner)):
    session, _, _, core = context
    return core.execute(text("""SELECT e.* FROM enterprises e JOIN enterprise_owners o ON e.id=o.enterprise_id
        WHERE o.account_id=:a ORDER BY e.id"""), {"a": session["account_id"]}).mappings().all()


class AccessRequest(Input):
    pass


@router.get("/access-request")
def access_state(context=Depends(owner)):
    session, _, _, core = context
    row = core.execute(text("""SELECT requested_at, approved_at FROM enterprise_access_requests
                            WHERE account_id=:a"""), {"a": session["account_id"]}).mappings().first()
    return {"username": session["username"], "account_id": session["account_id"],
            "status": ("approved" if row["approved_at"] else "pending") if row else "unlinked",
            "requested_at": row["requested_at"] if row else None}


@router.post("/access-request")
def request_review(payload: AccessRequest, context=Depends(owner)):
    session, _, _, core = context
    params = {"a": session["account_id"], "t": now()}
    if core.scalar(text("SELECT 1 FROM enterprise_owners WHERE account_id=:a"), params):
        raise HTTPException(409, "An enterprise is already linked.")
    core.execute(text("""INSERT INTO enterprise_access_requests(account_id,requested_at)
                      VALUES (:a,:t) ON CONFLICT(account_id) DO NOTHING"""), params)
    result = access_state(context)
    commit(core)
    return result


@router.post("/enterprises")
def create_enterprise(payload: EnterpriseCreate, context=Depends(owner)):
    session, _, _, core = context
    if core.scalar(text("""SELECT 1 FROM enterprise_access_requests
                      WHERE account_id=:a AND approved_at IS NULL"""), {"a":session["account_id"]}):
        raise HTTPException(409, "Existing business review is pending. Contact your operator.")
    def canonical(name):
        return " ".join(name.casefold().split())
    if any(canonical(n) == canonical(payload.company_name)
           for n in core.scalars(text("SELECT company_name FROM enterprises"))):
        raise HTTPException(409, "Cannot create this business. Request operator verification.")
    item = Enterprise(**payload.model_dump())
    core.add(item)
    core.flush()
    core.execute(text("INSERT INTO enterprise_owners VALUES (:id,:a,:at,:a,'created')"),
                 {"id": item.id, "a": session["account_id"], "at": now()})
    result = dict(id=item.id, **payload.model_dump())
    commit(core)
    return result


@router.get("/promotions")
def promotions(enterprise_id: int | None = None, category: str | None = None, context=Depends(owner)):
    session, _, _, core = context
    if enterprise_id is not None:
        owned(context, enterprise_id)
    return core.execute(text("""SELECT p.*, (SELECT max(version) FROM promotion_brief_versions b
       WHERE b.promotion_id=p.id) AS brief_version FROM deals_promotions p
       JOIN enterprise_owners o ON p.enterprise_id=o.enterprise_id WHERE o.account_id=:a
       AND (:e IS NULL OR p.enterprise_id=:e) AND (:cat IS NULL OR lower(p.category) LIKE '%'||lower(:cat)||'%')
       ORDER BY p.id DESC"""), {"a":session["account_id"], "e":enterprise_id, "cat":category}).mappings().all()


JSON_FIELDS = ("target_audience", "target_locations", "product_keywords", "preferred_creator_niches")


def get_brief(context, promotion_id, version=None):
    core = context[3]
    promo = core.query(DealPromotion).filter(DealPromotion.id==promotion_id).filter(
        DealPromotion.enterprise_id.in_(text("SELECT enterprise_id FROM enterprise_owners WHERE account_id=:actor"))
    ).params(actor=context[0]["account_id"]).one_or_none()
    if promo is None:
        raise HTTPException(403, "Promotion access denied.")
    row = core.execute(text("""SELECT * FROM promotion_brief_versions WHERE promotion_id=:p
       AND (:v IS NULL OR version=:v) ORDER BY version DESC LIMIT 1"""),
       {"p":promotion_id, "v":version}).mappings().first()
    if not row:
        raise HTTPException(404, "Unknown brief version.")
    result = dict(row, enterprise_id=promo.enterprise_id, title=promo.title, status=promo.status)
    for k in JSON_FIELDS:
        if result[k] is not None:
            result[k] = json.loads(result[k])
    return result


@router.get("/promotions/{promotion_id}")
def detail(promotion_id: int, version: int | None = None, context=Depends(owner)):
    return get_brief(context, promotion_id, version)


def save_brief(core, promo, payload, version):
    data = payload.model_dump(mode="json", exclude={"enterprise_id", "title", "status"})
    for k in JSON_FIELDS:
        if data[k] is not None:
            data[k] = json.dumps(data[k], allow_nan=False)
    data.update(promotion_id=promo.id, version=version, created_at=now())
    # Column names come exclusively from the validated model.
    columns = ",".join(data)
    values = ",".join(":"+k for k in data)
    core.execute(text(f"INSERT INTO promotion_brief_versions ({columns}) VALUES ({values})"), data)
    result = dict(id=promo.id, brief_version=version, **payload.model_dump())
    commit(core)
    return result


MASTER = {"enterprise_id","title","product_name","category","compensation_model","flat_fee",
          "commission_pct","min_demand_score","status"}


@router.post("/promotions")
def create_promotion(payload: PromotionCreate, context=Depends(owner), unique_name: bool = False):
    owned(context, payload.enterprise_id)
    core = context[3]
    # An optional retry guard for automation, serialized by actor's writer lock.
    if unique_name:
        existing = core.query(DealPromotion).filter_by(enterprise_id=payload.enterprise_id).all()
        if any(p.product_name.strip().casefold() == payload.product_name.casefold() for p in existing):
            raise HTTPException(409, "Promotion already exists. Open the saved brief.")
    promo = DealPromotion(**payload.model_dump(include=MASTER))
    core.add(promo)
    core.flush()
    return save_brief(core, promo, payload, 1)


@router.put("/promotions/{promotion_id}")
def edit_promotion(promotion_id: int, expected_version: int, payload: PromotionCreate, context=Depends(owner)):
    current = get_brief(context, promotion_id)
    if current["enterprise_id"] != payload.enterprise_id:
        raise HTTPException(403, "Cannot transfer promotion.")
    if current["version"] != expected_version:
        raise HTTPException(409, "Brief changed. Reload before editing.")
    core = context[3]
    promo = core.get(DealPromotion, promotion_id)
    for key, value in payload.model_dump(include=MASTER).items():
        setattr(promo, key, value)
    return save_brief(core, promo, payload, expected_version+1)


@router.get("/overview")
def overview(core: Session = Depends(get_core_db)):
    return core.execute(text("""SELECT (SELECT count(*) FROM enterprises) AS enterprises,
        (SELECT count(*) FROM deals_promotions) AS promotions,
        (SELECT count(*) FROM campaign_creator_assignments WHERE status IN
         ('proposed','accepted','active')) AS assignments""")).mappings().one()


def _listing_payload(item: CreatorPromotionListing) -> dict:
    return {
        "id": item.id,
        "sim_creator_id": item.sim_creator_id,
        "creator_handle": item.creator_handle,
        "creator_name": item.creator_name,
        "niche": item.niche,
        "followers": item.followers,
        "engagement_rate": item.engagement_rate,
        "total_comments_tracked": item.total_comments_tracked,
        "high_intent_comments": item.high_intent_comments,
        "audience_demand_score": item.audience_demand_score,
        "promotion_fit_score": item.promotion_fit_score,
        "recommended_fee": item.recommended_fee,
        "available_for_promo": item.available_for_promo,
        "promotion_status": item.promotion_status,
        "updated_at": (
            item.updated_at.isoformat()
            if item.updated_at
            else None
        ),
    }


@router.get("/creators")
def list_enterprise_creators(
    niche: str | None = Query(default=None),
    min_demand_score: float = Query(default=0.0, ge=0),
    available_only: bool = Query(default=False),
    promotion_status: str | None = Query(default=None),
    sort_by: str = Query(default="promotion_fit_score"),
    limit: int = Query(default=50, ge=1, le=200),
    sim_db: Session = Depends(get_sim_db),
    core_db: Session = Depends(get_core_db),
):
    active_ids = [cid for cid, in sim_db.query(SimCreator.id).filter(SimCreator.is_active.is_(True))]
    query = core_db.query(CreatorPromotionListing).filter(
        CreatorPromotionListing.sim_creator_id.in_(active_ids),
        CreatorPromotionListing.audience_demand_score
        >= min_demand_score
    )

    if niche and niche.strip():
        query = query.filter(
            CreatorPromotionListing.niche.ilike(
                f"%{niche.strip()}%"
            )
        )

    if available_only:
        query = query.filter(
            CreatorPromotionListing.available_for_promo.is_(True)
        )

    if promotion_status and promotion_status.strip():
        query = query.filter(
            CreatorPromotionListing.promotion_status
            == promotion_status.strip()
        )

    sort_columns = {
        "promotion_fit_score": (
            CreatorPromotionListing.promotion_fit_score
        ),
        "audience_demand_score": (
            CreatorPromotionListing.audience_demand_score
        ),
        "follower_count": CreatorPromotionListing.followers,
        "engagement_rate": CreatorPromotionListing.engagement_rate,
    }

    sort_column = sort_columns.get(
        sort_by,
        CreatorPromotionListing.promotion_fit_score,
    )

    items = (
        query.order_by(
            sort_column.desc(),
            CreatorPromotionListing.id.asc(),
        )
        .limit(limit)
        .all()
    )

    return [
        _listing_payload(item)
        for item in items
    ]


def live(context, cid):
    _, sim, runtime, _ = context
    return sim.execute(monitoring.live_links(runtime.monitoring).where(
        runtime.schema.links.c.creator_id == cid)).mappings().first()


def listing(core, cid):
    return core.query(CreatorPromotionListing).filter_by(sim_creator_id=cid).one_or_none()


@router.post("/creators/{sim_creator_id}/assign-promotion")
def propose(sim_creator_id: int, payload: Proposal, context=Depends(owner)):
    owned(context, payload.enterprise_id)
    brief = get_brief(context, payload.promotion_id)
    core = context[3]
    if payload.brief_version is not None and payload.brief_version != brief["version"]:
        raise HTTPException(409, "The brief has changed. Refresh before proposing.")
    if brief["enterprise_id"] != payload.enterprise_id:
        raise HTTPException(403, "Promotion belongs to another enterprise.")
    item = listing(core, sim_creator_id)
    link = live(context, sim_creator_id)
    if (not item or not link or link["handle"] != item.creator_handle or not item.available_for_promo
            or item.promotion_id or item.enterprise_id or item.promotion_status != "available"
            or item.audience_demand_score < brief["min_demand_score"] or brief["status"] != "active"
            or (brief["ends_at"] and datetime.fromisoformat(brief["ends_at"]) <= datetime.now(timezone.utc))):
        raise HTTPException(409, "Requires an eligible, available, connected creator and an open campaign.")
    fee = next(x for x in (payload.proposed_fee, payload.agreed_fee, brief["flat_fee"]) if x is not None)
    try:
        aid = core.scalar(text("""INSERT INTO campaign_creator_assignments
            (enterprise_id,promotion_id,brief_version,creator_source,creator_source_id,sim_creator_id,
             link_id,status,proposed_fee,commission_pct,created_at,updated_at)
            VALUES (:e,:p,:v,'instagram_backend',:source,:cid,:link,'proposed',:fee,:pct,:at,:at)
            RETURNING id"""), dict(e=payload.enterprise_id,p=payload.promotion_id,v=brief["version"],
                source=str(sim_creator_id),cid=sim_creator_id,link=link["id"],fee=fee,
                pct=brief["commission_pct"],at=now()))
    except IntegrityError:
        raise HTTPException(409, "Assignment conflict.") from None
    item.available_for_promo = False
    item.promotion_status = "proposed"
    item.enterprise_id, item.promotion_id = payload.enterprise_id, payload.promotion_id
    commit(core)
    return {"id":aid,"status":"proposed","brief_version":brief["version"]}


@router.get("/assignments")
def history(enterprise_id: int | None = None, context=Depends(actor)):
    session, sim, runtime, core = context
    query = """SELECT a.*, b.product_name, e.company_name, l.creator_handle, l.creator_name, l.engagement_rate
        FROM campaign_creator_assignments a JOIN creator_promotion_listings l ON l.sim_creator_id=a.sim_creator_id
        JOIN promotion_brief_versions b ON b.promotion_id=a.promotion_id AND b.version=a.brief_version
        JOIN enterprises e ON e.id=a.enterprise_id """
    if session["role"] == "enterprise":
        if enterprise_id is not None:
            owned(context, enterprise_id)
        rows = core.execute(text(query+"""JOIN enterprise_owners o ON o.enterprise_id=a.enterprise_id
            WHERE o.account_id=:account AND (:e IS NULL OR a.enterprise_id=:e) ORDER BY a.id DESC"""),
            dict(account=session["account_id"],e=enterprise_id)).mappings().all()
    elif session["role"] == "creator" and enterprise_id is None:
        rows = []
        for link in sim.execute(monitoring.live_links(runtime.monitoring).where(
                runtime.schema.links.c.core_account_id == session["account_id"])).mappings():
            rows.extend(core.execute(text(query+" WHERE a.link_id=:l AND a.sim_creator_id=:c ORDER BY a.id DESC"),
                         dict(l=link["id"],c=link["creator_id"])).mappings().all())
    else:
        raise HTTPException(403)
    managed = set(core.scalars(text("SELECT assignment_id FROM campaign_invitations WHERE assignment_id IS NOT NULL")))
    return [{k:v for k,v in row.items() if k!="link_id"} for row in rows if row["id"] not in managed]


@router.post("/assignments/{assignment_id}/transition")
def transition(assignment_id: int, payload: Transition, context=Depends(actor)):
    session, _, _, core = context
    row = core.execute(text("SELECT * FROM campaign_creator_assignments WHERE id=:i"),
                       dict(i=assignment_id)).mappings().first()
    if not row:
        raise HTTPException(404)
    if core.scalar(text("SELECT 1 FROM campaign_invitations WHERE assignment_id=:i"), dict(i=assignment_id)):
        raise HTTPException(409, "Use Campaign Manager.")
    link = live(context, row["sim_creator_id"])
    item = listing(core, row["sim_creator_id"])
    state = payload.status
    if state in ("accepted","rejected"):
        if session["role"]!="creator" or not link or link["core_account_id"]!=session["account_id"]:
            raise HTTPException(403)
    else:
        owner(context)
        owned(context,row["enterprise_id"])
    if state!="cancelled" and (not link or link["id"]!=row["link_id"] or link["handle"]!=item.creator_handle):
        raise HTTPException(403)
    allowed = {"proposed":{"accepted","rejected","cancelled"}, "accepted":{"active","cancelled"},
               "active":{"completed","cancelled"}}
    if state not in allowed.get(row["status"],set()) or item.promotion_id!=row["promotion_id"]:
        raise HTTPException(409, "Invalid assignment transition.")
    if state in ("accepted","active"):
        dates = core.execute(text("""SELECT starts_at,ends_at,p.status FROM promotion_brief_versions b
            JOIN deals_promotions p ON p.id=b.promotion_id WHERE promotion_id=:p AND version=:v"""),
            dict(p=row["promotion_id"],v=row["brief_version"])).mappings().one()
        at = datetime.now(timezone.utc)
        if (dates["status"]!="active" or (dates["ends_at"] and at>=datetime.fromisoformat(dates["ends_at"]))
                or (state=="active" and dates["starts_at"] and at<datetime.fromisoformat(dates["starts_at"]))):
            raise HTTPException(409, "Campaign outside active dates.")
    core.execute(text("""UPDATE campaign_creator_assignments SET status=:s,updated_at=:at,
        agreed_fee=CASE WHEN :s='accepted' THEN proposed_fee ELSE agreed_fee END,
        accepted_at=CASE WHEN :s='accepted' THEN :at ELSE accepted_at END,
        rejected_at=CASE WHEN :s='rejected' THEN :at ELSE rejected_at END WHERE id=:i"""),
        dict(s=state,at=now(),i=assignment_id))
    item.promotion_status = state
    if state in ("completed","cancelled","rejected"):
        item.enterprise_id = item.promotion_id = None
        item.available_for_promo = True
        item.promotion_status = "available"
    commit(core)
    return {"id":assignment_id,"status":state}


@router.get("/promotions/{promotion_id}/briefs/{version}/recommend")
def recommend(promotion_id: int, version: int, context=Depends(owner), sim_db: Session=Depends(get_sim_db)):
    from backend.services.instagram_ai_bridge import recommend_instagram_creators
    b = get_brief(context,promotion_id,version)
    if not b["product_description"]:
        raise HTTPException(422,"Add a product description before matching.")
    product = dict(product_name=b["product_name"], product_description=b["product_description"],
                   product_category=b["category"], marketing_budget=b["campaign_budget"],
                   campaign_goal=b["campaign_objective"], campaign_objective=b["campaign_objective"],
                   target_location=", ".join(b["target_locations"] or []) or None,
                   target_customer_interests=(b["target_audience"] or {}).get("interests"),
                   product_keywords=b["product_keywords"],
                   target_locations=b["target_locations"], preferred_niches=b["preferred_creator_niches"])
    for key in ("age","gender"):
        product["target_customer_"+key] = (b["target_audience"] or {}).get(key)
    result = recommend_instagram_creators(sim_db,{k:v for k,v in product.items() if v is not None},
                                          candidate_source="instagram_backend")
    return {"promotion_id":promotion_id,"brief_version":version,"result":result}


class RunOptions(Input):
    source: Literal["combined", "instagram_backend", "synthetic_dataset"] = "combined"
    limit: int = Field(default=50, ge=1, le=200)
    strict_budget: bool = False


def decoded(row):
    obj = dict(row)
    for k in ("product_context","nlp_context","filters","ranking_weights","semantic_weights",
              "display","components","match_autopsy","trust_radar"):
        if obj.get(k) is not None:
            obj[k] = json.loads(obj[k])
    obj.pop("requested_by", None)
    return obj


def saved_run(context, run_id, completed=False):
    row = context[3].execute(text("""SELECT r.* FROM ai_match_runs r JOIN enterprise_owners o
        ON o.enterprise_id=r.enterprise_id WHERE r.id=:id AND o.account_id=:a"""),
        dict(id=run_id,a=context[0]["account_id"])).mappings().first()
    if not row:
        raise HTTPException(404, "Run unavailable.")
    if completed and row["status"]!="completed":
        raise HTTPException(409, "Results are unavailable for this run.")
    return decoded(row)


def classify(context, brief, rows):
    _, sim, runtime, core = context
    items = {x.sim_creator_id:x for x in core.query(CreatorPromotionListing)}
    links = {x.creator_id:x.handle for x in sim.execute(monitoring.live_links(runtime.monitoring))}
    active = dict(sim.execute(text("SELECT id,handle FROM sim_creators WHERE is_active=1")).all())
    latest = get_brief(context,brief["promotion_id"])
    for row in rows:
        cid = row["sim_creator_id"]
        item = items.get(cid)
        row["available"] = int(item.available_for_promo) if item else None
        if cid is None:
            reason = "Synthetic discovery only"
        elif cid not in active:
            reason = "Inactive profile"
        elif not item:
            reason = "No marketplace listing"
        elif item.promotion_id or item.enterprise_id or item.promotion_status!="available":
            reason = "Already assigned or reserved"
        elif not item.available_for_promo:
            reason = "Unavailable"
        elif active[cid]!=item.creator_handle or links.get(cid)!=item.creator_handle:
            reason = "Requires a matching live creator connection"
        elif item.audience_demand_score < brief["min_demand_score"]:
            reason = "Below minimum demand"
        elif latest["version"]!=brief["version"]:
            reason = "Superseded brief"
        elif latest["status"]!="active" or (brief["ends_at"] and
                datetime.fromisoformat(brief["ends_at"]) <= datetime.now(timezone.utc)):
            reason = "Campaign closed"
        else:
            reason = "Eligible for proposal"
        row.update(assignment_eligible=int(reason=="Eligible for proposal"),eligibility_reason=reason)


def execute_run(request, response, core, db, promotion_id=None, version=None, options=None, previous=None):
    # Two short authorization transactions bracket inference. No writer lock during model work.
    with contextmanager(actor)(request,response,core) as ctx:
        owner(ctx)
        if previous is not None:
            prior = saved_run(ctx,previous)
            promotion_id,version = prior["promotion_id"],prior["brief_version"]
            options = RunOptions(source=prior["requested_source"],**prior["filters"])
        b = get_brief(ctx,promotion_id,version)
        filters = options.model_dump(exclude={"source"})
        if options.strict_budget and not b["campaign_budget"]:
            raise HTTPException(422,"Strict budget requires a positive campaign budget.")
        account = ctx[0]["account_id"]
        run_id = core.scalar(text("""INSERT INTO ai_match_runs
            (enterprise_id,promotion_id,brief_version,requested_by,product_context,requested_source,
             requested_mode,filters,input_sha256,started_at,status,rerun_of)
            VALUES (:e,:p,:v,:a,:b,:s,'hybrid',:f,:h,:t,'running',:prev) RETURNING id"""),
            dict(e=b["enterprise_id"],p=promotion_id,v=version,a=account,b=saved.encode(b),s=options.source,
                 f=saved.encode(filters),h=saved.digest([b,options.model_dump()]),t=now(),prev=previous))
        commit(core)
    try:
        metadata, rows = saved.compute(db,b,options.source,filters)
        db.rollback()
        with contextmanager(actor)(request,response,core) as ctx:
            owner(ctx)
            owned(ctx,b["enterprise_id"])
            classify(ctx,b,rows)
            end = now()
            for row in rows:
                row.update(run_id=run_id,created_at=end)
            if rows:
                fields = list(rows[0])
                core.execute(text("INSERT INTO ai_match_results ("+",".join(fields)+") VALUES ("+
                                  ",".join(":"+k for k in fields)+")"),rows)
            metadata.update(completed_at=end,status="completed")
            core.execute(text("UPDATE ai_match_runs SET "+",".join(k+"=:"+k for k in metadata)+
                              " WHERE id=:id"),dict(metadata,id=run_id))
            result = saved_run(ctx,run_id,True)
            commit(core)
            return result
    except Exception as exc:
        core.rollback()
        core.execute(text("""UPDATE ai_match_runs SET status='failed', completed_at=:t,
                        failure='Matching unavailable. Check the brief and model configuration.'
                        WHERE id=:id AND status='running'"""),dict(id=run_id,t=now()))
        commit(core)
        if isinstance(exc, HTTPException):
            raise
        raise HTTPException(503, f"Match run {run_id} failed. No results published.") from None


@router.post("/promotions/{promotion_id}/briefs/{version}/runs", status_code=201)
def create_run(promotion_id:int, version:int, options:RunOptions, request:Request, response:Response,
               core:Session=Depends(get_core_db), db:Session=Depends(get_sim_db)):
    return execute_run(request,response,core,db,promotion_id,version,options)


@router.post("/runs/{run_id}/rerun",status_code=201)
def rerun(run_id:int,request:Request,response:Response,core:Session=Depends(get_core_db),db:Session=Depends(get_sim_db)):
    return execute_run(request,response,core,db,previous=run_id)


@router.get("/promotions/{promotion_id}/runs")
def run_list(promotion_id:int,context=Depends(owner)):
    get_brief(context,promotion_id)
    return [decoded(r) for r in context[3].execute(text("""SELECT * FROM ai_match_runs
        WHERE promotion_id=:p ORDER BY id DESC"""),dict(p=promotion_id)).mappings()]


@router.get("/runs/{run_id}")
def run_detail(run_id:int,context=Depends(owner)):
    return saved_run(context,run_id)


@router.get("/runs/{run_id}/results")
def results(run_id:int,page:int=Query(1,ge=1,le=100000),size:int=Query(25,ge=1,le=200),context=Depends(owner)):
    run = saved_run(context,run_id,True)
    rows = context[3].execute(text("""SELECT * FROM ai_match_results WHERE run_id=:id
        ORDER BY rank LIMIT :n OFFSET :offset"""),dict(id=run_id,n=size,offset=(page-1)*size)).mappings()
    return dict(total=run["result_count"],page=page,results=[decoded(r) for r in rows])


@router.get("/runs/{run_id}/compare/{other_id}")
def compare_runs(run_id:int,other_id:int,context=Depends(owner)):
    first,second = [saved_run(context,i,True) for i in (run_id,other_id)]
    if first["enterprise_id"]!=second["enterprise_id"]:
        raise HTTPException(403)
    records = {}
    for row in context[3].execute(text("""SELECT run_id,rank,candidate_source,external_id,match_score,display
            FROM ai_match_results WHERE run_id IN (:a,:b) ORDER BY rank"""),dict(a=run_id,b=other_id)).mappings():
        key = row["candidate_source"],row["external_id"]
        item = records.setdefault(key,dict(source=key[0],external_id=key[1],name=json.loads(row["display"])["name"]))
        item["current" if row["run_id"]==run_id else "previous"] = dict(rank=row["rank"],score=row["match_score"])
    return list(records.values())
