"""Loopback split-platform creator authorization and commercial profile."""
from decimal import Decimal
import hmac
import secrets
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import delete, func, insert, select, update
from typing import Annotated

from backend.api.audience_accounts import assert_owner, runtime_for
from backend.services import audience_auth as auth, monitoring as gate

router = APIRouter(prefix="/api/onboarding")
TTL = 600
POLICY_VERSION = 1
APPLICATION = "DealSense AI"
APPROVED_CALLBACK = "/dealsense/creator/onboarding"
DECLINED_CALLBACK = "/dealsense/creator/connected"
HISTORY_DAYS = 0


class Start(BaseModel):
    instagram_username: str | None = Field(default=None, max_length=96)


class Decision(BaseModel):
    approve: bool
    creator_id: int = Field(gt=0)


class CommercialProfile(BaseModel):
    declared_niche: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
    expected_compensation: Decimal = Field(ge=0, le=1_000_000, decimal_places=2, max_digits=9)


def runtime_for_platform(request, response, platform):
    runtime = runtime_for(request)
    if not runtime.onboarding_ready:
        raise HTTPException(501, "Cross-platform onboarding is unavailable in this runtime.")
    auth.require_origin(request, runtime)
    if request.headers.get("origin") != runtime.platform_origins[platform]:
        raise HTTPException(403, "Continue onboarding from the appropriate platform.")
    response.headers["Cache-Control"] = "no-store"
    return runtime


def ticket_name(runtime):
    return "ds_local_creator_handoff" if runtime.loopback_http else "__Host-ds_creator_handoff"


def handoff(db, request, runtime, core):
    ticket = request.cookies.get(ticket_name(runtime), "")
    table = runtime.schema.onboarding_handoff
    row = gate.row(db, select(table).where(
        table.c.core_session_id == core["id"],
        table.c.digest == auth.digest(runtime, "creator-handoff", ticket),
        table.c.expires_at > auth.now(),
        table.c.policy_version == POLICY_VERSION,
        table.c.creator_id.is_not(None),
    ))
    if not row:
        raise HTTPException(404, "This authorization request expired or was already used. Start again in DealSense.")
    return row


def link_for(db, runtime, core):
    table = runtime.schema.links
    return gate.row(db, gate.live_links(runtime.monitoring).where(
        table.c.core_account_id == core["account_id"]
    ).order_by(table.c.created_at, table.c.id).limit(1))


def core_for_handoff(db, request, runtime):
    # The short access token may expire while the creator signs in on Instagram.
    # Check the current refresh session without rotating it on the other origin.
    session, presented = auth.refresh_session(db, request, runtime, "core")
    if not hmac.compare_digest(session["refresh_digest"], presented):
        raise HTTPException(401, "Sign in to DealSense again.")
    if session["role"] != "creator":
        raise HTTPException(403, "A DealSense creator account is required.")
    return session


def creator_profile(db, schema, condition):
    creator = schema.creators
    return gate.row(db, select(creator.c.id, creator.c.handle, creator.c.display_name).join(
        schema.owners, schema.owners.c.creator_id == creator.c.id
    ).join(schema.accounts["social"], schema.accounts["social"].c.id == schema.owners.c.account_id).where(
        condition, creator.c.is_active.is_(True),
        schema.accounts["social"].c.active.is_(True), schema.accounts["social"].c.role == "creator",
    ).order_by(creator.c.id).limit(1))


def clear_ticket(response, runtime):
    response.delete_cookie(ticket_name(runtime), httponly=True, secure=not runtime.loopback_http, samesite="strict")


@router.post("/core/start")
def start(form: Start, request: Request, response: Response):
    runtime = runtime_for_platform(request, response, "core")
    ticket = secrets.token_urlsafe(32)
    with runtime.transaction() as db:
        account = auth.require_session(db, request, runtime, "core", write=True, role="creator")
    auth.rate_limit(runtime, "core", request, "creator-handoff", account["account_id"], maximum=12)
    with runtime.transaction(write=True) as db:
        core = auth.require_session(db, request, runtime, "core", write=True, role="creator")
        schema = runtime.schema
        link = link_for(db, runtime, core)
        if form.instagram_username:
            name = auth.username(form.instagram_username)
            profile = creator_profile(db, schema, func.lower(func.ltrim(schema.creators.c.handle, "@")) == name)
        elif link:
            profile = creator_profile(db, schema, schema.creators.c.id == link["creator_id"])
        else:
            raise HTTPException(422, "Enter the username of the Instagram creator you intend to connect.")
        if not profile:
            raise HTTPException(404, "No active, provisioned Instagram creator matches that username.")
        if link and link["creator_id"] != profile["id"]:
            raise HTTPException(409, "This DealSense account already has a different verified Instagram profile.")
        if db.scalar(select(schema.links.c.id).where(
            schema.links.c.creator_id == profile["id"], schema.links.c.ended_at.is_(None),
            schema.links.c.core_account_id != core["account_id"],
        )):
            raise HTTPException(409, "This Instagram profile already has a different verified DealSense account.")
        table = schema.onboarding_handoff
        db.execute(delete(table).where(table.c.core_session_id == core["id"]))
        db.execute(insert(table).values(core_session_id=core["id"], creator_id=profile["id"],
                   policy_version=POLICY_VERSION, digest=auth.digest(runtime, "creator-handoff", ticket),
                   expires_at=auth.now() + TTL))
    response.set_cookie(ticket_name(runtime), ticket, max_age=TTL, httponly=True,
                        secure=not runtime.loopback_http, samesite="strict")
    return {"authorization_url": runtime.platform_origins["social"] + "/authorize"}


@router.post("/core/cancel")
def cancel(request: Request, response: Response):
    runtime = runtime_for_platform(request, response, "core")
    with runtime.transaction(write=True) as db:
        core = auth.require_session(db, request, runtime, "core", write=True, role="creator")
        table = runtime.schema.onboarding_handoff
        token = request.cookies.get(ticket_name(runtime), "")
        db.execute(delete(table).where(table.c.core_session_id == core["id"],
                                      table.c.digest == auth.digest(runtime, "creator-handoff", token)))
    clear_ticket(response, runtime)
    return {"cancelled": True}


@router.get("/social")
def preview(request: Request, response: Response):
    runtime = runtime_for_platform(request, response, "social")
    with runtime.transaction() as db:
        core = core_for_handoff(db, request, runtime)
        pending = handoff(db, request, runtime, core)
        schema = runtime.schema
        expected = creator_profile(db, schema, schema.creators.c.id == pending["creator_id"])
        if not expected:
            raise HTTPException(404, "The requested Instagram creator is no longer available.")
        try:
            social = auth.require_session(db, request, runtime, "social")
        except HTTPException as failure:
            if failure.status_code != 401:
                raise
            social = None

        current = None
        matches = False
        if social:
            owned = creator_profile(db, schema, schema.owners.c.account_id == social["account_id"])
            matches = (social["role"] == "creator" and db.scalar(select(schema.owners.c.account_id)
                .where(schema.owners.c.creator_id == expected["id"])) == social["account_id"])
            current = dict(expected if matches else owned) if (matches or owned) else {
                "id": None, "handle": "@" + social["username"], "display_name": social["username"],
            }
        return {"application": APPLICATION, "requester": core["username"], "expected": dict(expected),
                "current": current, "can_decide": matches, "purpose": gate.PURPOSE, "scopes": sorted(gate.READ_SCOPES),
                "history_days": HISTORY_DAYS, "duration_days": gate.GRANT_TTL // gate.DAY, "expires_at": pending["expires_at"]}


@router.post("/social/decision")
def authorize(form: Decision, request: Request, response: Response):
    runtime = runtime_for_platform(request, response, "social")
    with runtime.transaction(write=True) as db:
        social = auth.require_session(db, request, runtime, "social", write=True, role="creator")
        core = core_for_handoff(db, request, runtime)
        pending = handoff(db, request, runtime, core)
        intended = pending["creator_id"]
        if form.creator_id != intended:
            raise HTTPException(403, "The decision must match the intended Instagram creator.")
        schema = runtime.schema
        assert_owner(db, schema, social, intended)
        if form.approve:
            link = link_for(db, runtime, core)
            if link and (link["creator_id"] != intended or link["social_account_id"] != social["account_id"]):
                raise HTTPException(409, "The DealSense account has a different linked creator.")
            if not link:
                if db.scalar(select(schema.links.c.id).where(
                    schema.links.c.creator_id == intended, schema.links.c.ended_at.is_(None)
                )):
                    raise HTTPException(409, "This Instagram profile already has a linked DealSense account.")
                link_id = str(uuid4())
                db.execute(insert(schema.links).values(id=link_id, creator_id=intended,
                    core_account_id=core["account_id"], social_account_id=social["account_id"], created_at=auth.now()))
                link = gate.require_link(db, runtime.monitoring, link_id, "social", social["account_id"])
            current = gate.open_grant(db, runtime.monitoring, link["id"])
            if not current or gate.grant_status(current, gate.now()) == "expired":
                request_id = gate.submit(db, runtime.monitoring, link, core["account_id"], sorted(gate.READ_SCOPES), HISTORY_DAYS)
                gate.decide(db, runtime.monitoring, link, request_id, social["account_id"], True, HISTORY_DAYS)
        table = schema.onboarding_handoff
        db.execute(delete(table).where(table.c.core_session_id == pending["core_session_id"]))
    clear_ticket(response, runtime)
    callback = APPROVED_CALLBACK if form.approve else DECLINED_CALLBACK
    return {"approved": form.approve, "callback_url": runtime.platform_origins["core"] + callback}


@router.get("/core")
def status(request: Request, response: Response):
    runtime = runtime_for_platform(request, response, "core")
    with runtime.transaction() as db:
        core = auth.require_session(db, request, runtime, "core", role="creator")
        link = link_for(db, runtime, core)
        if not link:
            return {"linked_profile": None, "commercial": None, "monitoring": "not_linked"}
        table = runtime.schema.commercial
        profile = gate.row(db, select(table.c.declared_niche, table.c.expected_fee_minor, table.c.currency)
                           .where(table.c.link_id == link["id"]))
        grants = runtime.monitoring.grants
        latest = gate.row(db, select(grants).where(grants.c.link_id == link["id"])
                          .order_by(grants.c.version.desc()).limit(1))
        identity = creator_profile(db, runtime.schema, runtime.schema.creators.c.id == link["creator_id"])
        return {"linked_profile": dict(identity),
                "commercial": dict(profile) if profile else None,
                "monitoring": gate.grant_status(latest, gate.now()) if latest else "linked_without_consent"}


@router.put("/core/commercial")
def save_commercial(form: CommercialProfile, request: Request, response: Response):
    runtime = runtime_for_platform(request, response, "core")
    with runtime.transaction(write=True) as db:
        core = auth.require_session(db, request, runtime, "core", write=True, role="creator")
        link = link_for(db, runtime, core)
        current = gate.open_grant(db, runtime.monitoring, link["id"]) if link else None
        if not current or not gate.authorize(db, runtime.monitoring, current["id"], account_id=core["account_id"]):
            raise HTTPException(409, "An active creator consent grant is required to finish onboarding.")
        table = runtime.schema.commercial
        values = dict(declared_niche=form.declared_niche, expected_fee_minor=int(form.expected_compensation * 100),
                      currency="INR", updated_at=auth.now())
        if db.execute(update(table).where(table.c.link_id == link["id"]).values(**values)).rowcount == 0:
            db.execute(insert(table).values(link_id=link["id"], **values))
    return {"saved": True}
