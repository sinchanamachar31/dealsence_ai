"""Cross-site creator authorization for the simulated Instagram integration."""

import hashlib
import hmac
import secrets
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import insert, select, update
from sqlalchemy.exc import IntegrityError

from backend.api.audience_accounts import runtime_for
from backend.services import audience_auth as auth


router = APIRouter(prefix="/api/oauth", tags=["Creator Authorization"])

AUTHORIZATION_SECONDS = 300
CODE_SECONDS = 300
SCOPES = (
    "profile",
    "posts_reels",
    "content_categories",
    "audience_metrics",
    "engagement_metrics",
    "audience_interactions",
    "performance_analytics",
    "campaign_recommendations",
)


class AuthorizationDecision(BaseModel):
    state: str = Field(min_length=43, max_length=43)
    approve: bool


class AuthorizationExchange(BaseModel):
    state: str = Field(min_length=43, max_length=43)
    code: str = Field(min_length=43, max_length=43)


def _digest(runtime, scope, value):
    return hashlib.sha256(
        hmac.digest(runtime.secret, f"dealsense:{scope}".encode(), "sha256") + value.encode()
    ).hexdigest()


def _authorization(db, runtime, state):
    row = db.execute(
        select(runtime.schema.authorizations).where(
            runtime.schema.authorizations.c.state_digest == _digest(runtime, "oauth-state", state)
        )
    ).mappings().one_or_none()
    if not row:
        raise HTTPException(403, "The authorization request is invalid.")
    from backend.services.monitoring import effective_status
    if effective_status(row, auth.now()) in ("expired", "revoked"):
        raise HTTPException(403, "The authorization request has expired or ended.")
    return row


def _owned_creator(db, runtime, social_account_id):
    tables = runtime.schema
    rows = db.execute(
        select(tables.owners.c.creator_id, tables.creators.c.handle)
        .join(tables.creators, tables.creators.c.id == tables.owners.c.creator_id)
        .where(
            tables.owners.c.account_id == social_account_id,
            tables.creators.c.is_active.is_(True),
        )
    ).mappings().all()
    if len(rows) != 1:
        raise HTTPException(403, "The social account must own exactly one active creator profile.")
    return rows[0]


@router.post("/authorization/start", status_code=201)
def start_authorization(request: Request):
    runtime = runtime_for(request)
    auth.require_origin(request, runtime)
    auth.rate_limit(runtime, "core", request, "oauth", maximum=8)
    tables = runtime.schema
    with runtime.transaction(write=True) as db:
        session = auth.require_session(db, request, runtime, "core", role="creator", write=True)
        state = secrets.token_urlsafe(32)
        timestamp = auth.now()
        db.execute(insert(tables.authorizations).values(
            id=str(uuid4()),
            state_digest=_digest(runtime, "oauth-state", state),
            core_account_id=session["account_id"],
            core_session_id=session["id"],
            scopes=list(SCOPES),
            status="pending",
            created_at=timestamp,
            expires_at=timestamp + AUTHORIZATION_SECONDS,
        ))
    return {
        "state": state,
        "authorization_url": f"http://localhost:3000/oauth/authorize?state={state}",
        "expires_in": AUTHORIZATION_SECONDS,
    }


@router.get("/authorization")
def authorization_details(state: str, request: Request):
    runtime = runtime_for(request)
    tables = runtime.schema
    with runtime.transaction() as db:
        session = auth.require_session(db, request, runtime, "social", role="creator")
        row = _authorization(db, runtime, state)
        if row["status"] != "pending":
            raise HTTPException(409, "This authorization request has already been decided.")
        creator = _owned_creator(db, runtime, session["account_id"])
        return {
            "state": state,
            "creator_id": creator["creator_id"],
            "handle": creator["handle"],
            "scopes": list(SCOPES),
            "expires_at": row["expires_at"],
        }


@router.post("/authorization/decision")
def decide_authorization(form: AuthorizationDecision, request: Request):
    runtime = runtime_for(request)
    auth.require_origin(request, runtime)
    auth.rate_limit(runtime, "social", request, "oauth", maximum=8)
    tables = runtime.schema
    try:
        with runtime.transaction(write=True) as db:
            session = auth.require_session(db, request, runtime, "social", role="creator", write=True)
            row = _authorization(db, runtime, form.state)
            if row["status"] != "pending":
                raise HTTPException(409, "This authorization request has already been decided.")
            creator = _owned_creator(db, runtime, session["account_id"])
            timestamp = auth.now()
            code = None
            values = {
                "creator_id": creator["creator_id"],
                "social_account_id": session["account_id"],
                "status": "approved" if form.approve else "denied",
                "decided_at": timestamp,
            }
            if form.approve:
                code = secrets.token_urlsafe(32)
                values.update(code_digest=_digest(runtime, "oauth-code", code),
                              expires_at=timestamp + CODE_SECONDS)
            db.execute(update(tables.authorizations).where(
                tables.authorizations.c.id == row["id"]
            ).values(**values))
    except IntegrityError:
        raise HTTPException(409, "This authorization request could not be completed.") from None
    return {
        "decision": "approved" if form.approve else "denied",
        "code": code,
        "redirect_uri": "http://localhost:3001/oauth/callback",
        "state": form.state,
    }


@router.post("/token", status_code=201)
def exchange_authorization(form: AuthorizationExchange, request: Request):
    runtime = runtime_for(request)
    auth.require_origin(request, runtime)
    auth.rate_limit(runtime, "core", request, "oauth", maximum=8)
    tables = runtime.schema
    try:
        with runtime.transaction(write=True) as db:
            core = auth.require_session(db, request, runtime, "core", role="creator", write=True)
            row = _authorization(db, runtime, form.state)
            if (
                row["status"] != "approved"
                or row["core_account_id"] != core["account_id"]
                or row["core_session_id"] != core["id"]
                or not row["code_digest"]
                or not hmac.compare_digest(row["code_digest"], _digest(runtime, "oauth-code", form.code))
            ):
                raise HTTPException(403, "The authorization code is invalid.")
            existing = db.execute(
                select(tables.links).where(
                    tables.links.c.creator_id == row["creator_id"],
                    tables.links.c.ended_at.is_(None),
                ).with_for_update()
            ).mappings().one_or_none()
            if existing and (
                existing["core_account_id"] != row["core_account_id"]
                or existing["social_account_id"] != row["social_account_id"]
            ):
                raise HTTPException(409, "This creator profile is already linked to another account.")
            if existing:
                link_id = existing["id"]
            else:
                link_id = str(uuid4())
                db.execute(insert(tables.links).values(
                    id=link_id,
                    creator_id=row["creator_id"],
                    core_account_id=row["core_account_id"],
                    social_account_id=row["social_account_id"],
                    created_at=auth.now(),
                ))
            db.execute(update(tables.authorizations).where(
                tables.authorizations.c.id == row["id"]
            ).values(status="exchanged", used_at=auth.now()))
            creator = db.execute(
                select(tables.creators.c.handle).where(tables.creators.c.id == row["creator_id"])
            ).scalar_one()
    except IntegrityError:
        raise HTTPException(409, "The creator profile is already linked.") from None
    return {"link_id": link_id, "creator_id": row["creator_id"], "handle": creator, "connected": True}


class RevokeAuthorization(BaseModel):
    creator_id: int = Field(gt=0)


@router.post("/revoke")
def revoke_authorization(form: RevokeAuthorization, request: Request):
    runtime = runtime_for(request)
    auth.require_origin(request, runtime)
    tables = runtime.schema
    with runtime.transaction(write=True) as db:
        core = auth.require_session(db, request, runtime, "core", role="creator", write=True)
        link = db.execute(
            select(tables.links).where(
                tables.links.c.creator_id == form.creator_id,
                tables.links.c.core_account_id == core["account_id"],
                tables.links.c.ended_at.is_(None),
            ).with_for_update()
        ).mappings().one_or_none()
        if not link:
            raise HTTPException(404, "No active creator connection was found.")
        timestamp = auth.now()
        db.execute(update(tables.links).where(tables.links.c.id == link["id"]).values(ended_at=timestamp))
        db.execute(update(tables.authorizations).where(
            tables.authorizations.c.core_account_id == core["account_id"],
            tables.authorizations.c.creator_id == form.creator_id,
            tables.authorizations.c.status == "exchanged",
            tables.authorizations.c.ended_at.is_(None),
        ).values(status="revoked", ended_at=timestamp))
    return {"creator_id": form.creator_id, "revoked": True}
