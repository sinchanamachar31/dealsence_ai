
"""Separate social approval and core request, evidence and notification routes."""
import asyncio
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from starlette.concurrency import run_in_threadpool

from backend.api.audience_accounts import runtime_for
from backend.services import audience_auth as auth, monitoring as gate, observation_worker

router = APIRouter(prefix="/api/monitoring")


class RequestConsent(BaseModel):
    scopes: list[str] = Field(min_length=3, max_length=6)
    history_days: int = 0


class DecideConsent(BaseModel):
    approve: bool
    history_days: int = 0


def monitoring_runtime(request):
    runtime = runtime_for(request)
    if not runtime.monitoring_ready:
        raise HTTPException(501, "Apply the explicit isolated monitoring migration first.")
    return runtime


@router.get("/available")
def available(request: Request, response: Response):
    runtime = getattr(request.app.state, "audience_runtime", None)
    response.headers["Cache-Control"] = "no-store"
    return {"available": bool(runtime and runtime.monitoring_ready)}


def link_status(db, schema, link):
    requests, grants = schema.requests, schema.grants
    timestamp = gate.now()
    history = list(db.execute(select(requests).where(requests.c.link_id == link["id"])
        .order_by(requests.c.created_at.desc(), requests.c.id).limit(20)).mappings())
    decisions = list(db.execute(select(grants).where(grants.c.link_id == link["id"])
        .order_by(grants.c.version.desc()).limit(20)).mappings())
    return {"id": link["id"], "handle": link["handle"], "creator_id": link["creator_id"],
            "requester_username": link["requester_username"],
            "requests": [{**item, "status": "expired" if item["status"] == "pending" and item["expires_at"] <= timestamp
                          else item["status"]} for item in history],
            "grants": [{**item, "status": gate.grant_status(item, timestamp)} for item in decisions]}


def snapshot(request, response, platform):
    runtime = monitoring_runtime(request)
    schema = runtime.monitoring
    response.headers["Cache-Control"] = "no-store"
    with runtime.transaction() as db:
        session = auth.require_session(db, request, runtime, platform, role="creator")
        account = session["account_id"]
        owner_column = schema.source.links.c[platform + "_account_id"]
        linked_accounts = gate.live_links(schema).add_columns(
            schema.source.accounts["core"].c.username.label("requester_username")
        )
        links = db.execute(linked_accounts.where(owner_column == account).order_by(
            schema.source.links.c.creator_id)).mappings().all()
        return [link_status(db, schema, link) for link in links]


@router.get("/core")
def core_monitoring(request: Request, response: Response):
    return snapshot(request, response, "core")


@router.get("/social")
def social_monitoring(request: Request, response: Response):
    return snapshot(request, response, "social")


def actor(request, runtime, platform):
    auth.require_origin(request, runtime)
    with runtime.transaction() as db:
        session = auth.require_session(db, request, runtime, platform, role="creator")
        auth.check_csrf(request, runtime, platform, session)
        return session["account_id"]


def live_actor(db, request, runtime, platform, account):
    session = auth.require_session(db, request, runtime, platform, role="creator", write=True)
    if session["account_id"] != account:
        raise HTTPException(403, "Your creator session changed.")


@router.post("/core/links/{link_id}/requests", status_code=201)
def request_consent(link_id: UUID, form: RequestConsent, request: Request):
    runtime = monitoring_runtime(request)
    schema = runtime.monitoring
    account = actor(request, runtime, "core")
    auth.rate_limit(runtime, "core", request, "monitoring", account, maximum=12)
    with runtime.transaction(write=True) as db:
        live_actor(db, request, runtime, "core", account)
        link = gate.require_link(db, schema, str(link_id), "core", account)
        request_id = gate.submit(db, schema, link, account, form.scopes, form.history_days)
    return {"request_id": request_id}


@router.post("/social/links/{link_id}/requests/{request_id}/decision")
def decide_consent(link_id: UUID, request_id: UUID, form: DecideConsent, request: Request):
    runtime = monitoring_runtime(request)
    schema = runtime.monitoring
    account = actor(request, runtime, "social")
    auth.rate_limit(runtime, "social", request, "monitoring", account, maximum=12)
    with runtime.transaction(write=True) as db:
        live_actor(db, request, runtime, "social", account)
        link = gate.require_link(db, schema, str(link_id), "social", account)
        grant_id = gate.decide(db, schema, link, str(request_id), account, form.approve, form.history_days)
    return {"grant_id": grant_id, "approved": form.approve}


@router.post("/social/links/{link_id}/grants/{grant_id}/revoke")
def revoke_consent(link_id: UUID, grant_id: UUID, request: Request):
    runtime = monitoring_runtime(request)
    schema = runtime.monitoring
    account = actor(request, runtime, "social")
    with runtime.transaction(write=True) as db:
        live_actor(db, request, runtime, "social", account)
        link = gate.require_link(db, schema, str(link_id), "social", account)
        grant = gate.open_grant(db, schema, link["id"])
        if not grant or grant["id"] != str(grant_id) or gate.grant_status(grant, gate.now()) == "expired":
            raise HTTPException(409, "No matching active grant.")
        gate.close_grant(db, schema, link, grant, "revoked", account)
    return {"status": "revoked"}


@router.get("/core/grants/{grant_id}/observations")
def observations(grant_id: UUID, request: Request, response: Response):
    runtime = monitoring_runtime(request)
    schema = runtime.monitoring
    response.headers["Cache-Control"] = "no-store"
    with runtime.transaction() as db:
        session = auth.require_session(db, request, runtime, "core", role="creator")
        if not gate.authorize(db, schema, str(grant_id), account_id=session["account_id"]):
            raise HTTPException(404, "Authorized evidence unavailable.")
        return gate.current_observations(db, schema, session["account_id"], str(grant_id))


@router.get("/core/links/{link_id}/failed-jobs")
def failed_jobs(link_id: UUID, request: Request, response: Response):
    runtime = monitoring_runtime(request)
    schema = runtime.monitoring
    response.headers["Cache-Control"] = "no-store"
    with runtime.transaction() as db:
        session = auth.require_session(db, request, runtime, "core", role="creator")
        link = gate.link_by_id(db, schema, str(link_id))
        if not link or link["core_account_id"] != session["account_id"]:
            raise HTTPException(404, "Linked creator unavailable.")
        grant = gate.open_grant(db, schema, link["id"])
        if not grant or not gate.authorize(db, schema, grant["id"], account_id=session["account_id"]):
            return []
        jobs = schema.jobs
        query = select(jobs.c.id, jobs.c.attempts, jobs.c.generation, jobs.c.updated_at, jobs.c.reason).where(
            jobs.c.grant_id == grant["id"], jobs.c.state == "failed").order_by(jobs.c.updated_at.desc()).limit(25)
        return [dict(item) for item in db.execute(query).mappings()]


@router.post("/core/links/{link_id}/jobs/{job_id}/replay")
def replay(link_id: UUID, job_id: UUID, request: Request):
    runtime = monitoring_runtime(request)
    schema = runtime.monitoring
    account = actor(request, runtime, "core")
    auth.rate_limit(runtime, "core", request, "monitoring_replay", account, maximum=5)
    with runtime.transaction(write=True) as db:
        live_actor(db, request, runtime, "core", account)
        link = gate.require_link(db, schema, str(link_id), "core", account)
        if not observation_worker.replay(db, schema, link, str(job_id), account):
            raise HTTPException(404, "No authorized failed job can be replayed.")
    return {"status": "ready"}


def notification_batch(runtime, request, previous, account=None):
    schema = runtime.monitoring
    notices = schema.notices
    with runtime.transaction() as db:
        session = auth.require_session(db, request, runtime, "core", role="creator")
        owner = session["account_id"]
        if account and owner != account:
            return None
        owned = notices.c.account_id == owner
        latest = gate.row(db, select(notices.c.position, notices.c.id).where(owned)
                          .order_by(notices.c.position.desc()).limit(1))
        cursor = db.scalar(select(notices.c.position).where(owned, notices.c.id == previous)) if previous else None
        if cursor is None:
            reset = "event: reset\ndata: {}\n\n"
            if latest:
                reset = f"id: {latest['id']}\n" + reset
            elif previous:
                reset = "id:\n" + reset
            return owner, latest["id"] if latest else None, [reset]
        rows = db.execute(select(notices.c.id).where(owned, notices.c.position > cursor)
                         .order_by(notices.c.position).limit(25)).scalars().all()
        return owner, rows[-1] if rows else previous, [f"id: {item}\nevent: update\ndata: {{}}\n\n" for item in rows]


@router.get("/core/events")
async def events(request: Request):
    runtime = monitoring_runtime(request)
    origin = request.headers.get("origin")
    if origin is not None and origin not in runtime.origins:
        raise HTTPException(403, "Stream origin is not allowed.")
    previous = request.headers.get("last-event-id", "")[:64] or None
    initial = await run_in_threadpool(notification_batch, runtime, request, previous)

    async def stream():
        account, cursor, notices = initial
        yield "retry: 2500\n\n"
        for notice in notices:
            yield notice
        for _ in range(15):
            await asyncio.sleep(1)
            if await request.is_disconnected():
                return
            try:
                batch = await run_in_threadpool(notification_batch, runtime, request, cursor, account)
            except HTTPException:
                return
            if not batch:
                return
            _, next_cursor, updates = batch
            if cursor is None and next_cursor is None:
                yield ": heartbeat\n\n"
            else:
                for notice in updates:
                    yield notice
            cursor = next_cursor

    return StreamingResponse(stream(), media_type="text/event-stream",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})
