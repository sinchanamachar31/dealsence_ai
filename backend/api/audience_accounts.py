
"""Public auth endpoints and double-authenticated creator linking."""
import secrets
from uuid import uuid4
from typing import Literal

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import insert, select, update
from sqlalchemy.exc import IntegrityError

from backend.services import audience_auth as auth

router = APIRouter(prefix="/api/accounts")
Platform = Literal["social", "core"]


class Login(BaseModel):
    username: str = Field(max_length=96)
    password: str = Field(max_length=128)


class Registration(Login):
    role: Literal["creator", "audience", "enterprise"]


class DemoRegistration(BaseModel):
    model_config = {"extra": "forbid"}
    core_password: str = Field(max_length=128, repr=False)
    social_password: str = Field(max_length=128, repr=False)
    display_name: str = Field(min_length=1, max_length=100, pattern=r"\S")
    niche: str = Field(min_length=1, max_length=80, pattern=r"\S")


@router.post("/demo/creator", status_code=201)
def demo_creator(form: DemoRegistration, request: Request, response: Response):
    from backend.services.demo_onboarding import register
    response.headers["Cache-Control"] = "no-store"
    return register(runtime_for(request), request, form)


class LinkStart(BaseModel):
    creator_id: int = Field(gt=0)
    password: str = Field(max_length=128)


class LinkConfirm(BaseModel):
    challenge: str = Field(min_length=43, max_length=43)


def runtime_for(request):
    runtime = getattr(request.app.state, "audience_runtime", None)
    if runtime is None:
        raise HTTPException(501, "Persistent accounts and interactions are unavailable in this mode.")
    return runtime


@router.get("/available")
def available(request: Request, response: Response):
    response.headers["Cache-Control"] = "no-store"
    return {"available": getattr(request.app.state, "audience_runtime", None) is not None}


@router.post("/{platform}/register", status_code=201)
def register(platform: Platform, form: Registration, request: Request, response: Response):
    runtime = runtime_for(request)
    auth.require_origin(request, runtime)
    name = auth.username(form.username)
    auth.rate_limit(runtime, platform, request, "register", name, maximum=5)
    permitted = {"audience"} if platform == "social" else {"creator", "enterprise"}
    if form.role not in permitted:
        raise HTTPException(403, "This account type requires authorized provisioning.")
    verifier = auth.credentials(form.password)
    try:
        with runtime.transaction(write=True) as db:
            account = auth.add_account(db, runtime, platform, name, form.role, verifier)
            session, refresh = auth.create_session(db, runtime, platform, account)
    except IntegrityError:
        raise HTTPException(409, "That username is unavailable.") from None
    return auth.issue(response, runtime, platform, session, refresh)


@router.post("/{platform}/login")
def login(platform: Platform, form: Login, request: Request, response: Response):
    runtime = runtime_for(request)
    auth.require_origin(request, runtime)
    name = auth.username(form.username)
    auth.rate_limit(runtime, platform, request, "login", name, maximum=8)
    accounts, credentials = runtime.schema.accounts[platform], runtime.schema.credentials[platform]
    with runtime.transaction() as db:
        account = db.execute(select(accounts.c.id, credentials.c.verifier).join(
            credentials, accounts.c.id == credentials.c.account_id
        ).where(accounts.c.username == name, accounts.c.active.is_(True))).one_or_none()
    if not account:
        # Match the costly verification path without creating a credential.
        auth.PASSWORDS.hash(form.password)
        raise HTTPException(401, "Invalid username or password.")
    if not auth.verify(account.verifier, form.password):
        raise HTTPException(401, "Invalid username or password.")
    replacement = auth.PASSWORDS.hash(form.password) if auth.PASSWORDS.check_needs_rehash(account.verifier) else None
    with runtime.transaction(write=True) as db:
        current = db.scalar(select(credentials.c.verifier).join(accounts, accounts.c.id == credentials.c.account_id)
                            .where(accounts.c.id == account.id, accounts.c.active.is_(True)).with_for_update())
        if current != account.verifier:
            raise HTTPException(401, "Invalid username or password.")
        if replacement:
            db.execute(update(credentials).where(credentials.c.account_id == account.id).values(verifier=replacement))
        session, refresh = auth.create_session(db, runtime, platform, account.id)
    return auth.issue(response, runtime, platform, session, refresh)


@router.get("/{platform}/session")
def session_state(platform: Platform, request: Request, response: Response):
    runtime = runtime_for(request)
    response.headers["Cache-Control"] = "no-store"
    with runtime.transaction() as db:
        session = auth.require_session(db, request, runtime, platform)
        return auth.public(runtime, platform, session)


@router.post("/{platform}/csrf")
def renewal_csrf(platform: Platform, request: Request, response: Response):
    runtime = runtime_for(request)
    auth.require_origin(request, runtime)
    response.headers["Cache-Control"] = "no-store"
    with runtime.transaction() as db:
        session, _ = auth.refresh_session(db, request, runtime, platform)
        return {"csrf": auth.csrf(runtime, platform, session)}


@router.post("/{platform}/refresh")
def refresh(platform: Platform, request: Request, response: Response):
    runtime = runtime_for(request)
    auth.require_origin(request, runtime)
    auth.rate_limit(runtime, platform, request, "refresh", maximum=24)
    with runtime.transaction(write=True) as db:
        result = auth.rotate(db, request, runtime, platform)
    if result is None:
        raise HTTPException(401, "The session was revoked. Sign in again.")
    return auth.issue(response, runtime, platform, *result)


@router.post("/{platform}/logout")
def logout(platform: Platform, request: Request, response: Response):
    runtime = runtime_for(request)
    auth.require_origin(request, runtime)
    sessions = runtime.schema.sessions[platform]
    with runtime.transaction(write=True) as db:
        session, _ = auth.refresh_session(db, request, runtime, platform, lock=True)
        auth.check_csrf(request, runtime, platform, session)
        db.execute(update(sessions).where(sessions.c.id == session["id"]).values(revoked_at=auth.now()))
    for kind in ("access", "refresh"):
        auth.cookie(response, runtime, platform, kind, "", 0)
    response.headers["Cache-Control"] = "no-store"
    return {"signed_out": True}


@router.get("/social/profiles/owned")
def owned_profiles(request: Request, response: Response):
    runtime = runtime_for(request)
    tables = runtime.schema
    response.headers["Cache-Control"] = "no-store"
    with runtime.transaction() as db:
        social = auth.require_session(db, request, runtime, "social", role="creator")
        rows = db.execute(select(tables.creators.c.id, tables.creators.c.handle).join(
            tables.owners, tables.creators.c.id == tables.owners.c.creator_id
        ).where(tables.creators.c.is_active.is_(True), tables.owners.c.account_id == social["account_id"]))
        return [dict(row) for row in rows.mappings()]


@router.get("/core/creator-links")
def creator_links(request: Request, response: Response):
    runtime = runtime_for(request)
    tables = runtime.schema
    response.headers["Cache-Control"] = "no-store"
    with runtime.transaction() as db:
        core = auth.require_session(db, request, runtime, "core", role="creator")
        rows = db.execute(select(
            tables.links.c.creator_id,
            tables.creators.c.handle,
        ).join(
            tables.creators, tables.creators.c.id == tables.links.c.creator_id
        ).where(tables.links.c.core_account_id == core["account_id"],
                tables.links.c.ended_at.is_(None), tables.creators.c.is_active.is_(True)))
        return [dict(row, monitoring=False) for row in rows.mappings()]


def assert_owner(db, tables, social, creator_id):
    owner = db.scalar(select(tables.owners.c.account_id).join(
        tables.creators, tables.creators.c.id == tables.owners.c.creator_id
    ).where(tables.creators.c.is_active.is_(True), tables.creators.c.id == creator_id).with_for_update())
    if owner != social["account_id"]:
        raise HTTPException(403, "The current social account does not own this profile.")


@router.post("/link/start", status_code=201)
def start_link(form: LinkStart, request: Request, response: Response):
    runtime = runtime_for(request)
    auth.require_origin(request, runtime)
    auth.rate_limit(runtime, "core", request, "link", maximum=8)
    tables = runtime.schema
    # Reauthentication happens outside the transaction holding the row locks.
    with runtime.transaction() as db:
        core = auth.require_session(db, request, runtime, "core", role="creator")
        verifier = db.scalar(select(tables.credentials["core"].c.verifier).where(
            tables.credentials["core"].c.account_id == core["account_id"]))
    if not auth.verify(verifier, form.password):
        raise HTTPException(403, "Creator reauthentication failed.")
    challenge = secrets.token_urlsafe(32)
    with runtime.transaction(write=True) as db:
        current = auth.require_session(db, request, runtime, "core", role="creator", write=True)
        social = auth.require_session(db, request, runtime, "social", role="creator")
        social = auth.lookup(db, runtime, "social", social["id"], lock=True)
        if not auth.live(social):
            raise HTTPException(401, "Sign in to continue.")
        if current["id"] != core["id"]:
            raise HTTPException(403, "The creator session changed.")
        assert_owner(db, tables, social, form.creator_id)
        from backend.services.demo_onboarding import check_binding
        check_binding(db, form.creator_id, current["account_id"])
        db.execute(insert(tables.challenges).values(
            digest=auth.digest(runtime, "link", challenge), creator_id=form.creator_id,
            core_session_id=current["id"], social_session_id=social["id"],
            core_account_id=current["account_id"], social_account_id=social["account_id"],
            expires_at=auth.now() + 300))
    response.headers["Cache-Control"] = "no-store"
    return {"challenge": challenge, "creator_id": form.creator_id, "expires_in": 300}


@router.post("/link/confirm", status_code=201)
def confirm_link(form: LinkConfirm, request: Request):
    runtime = runtime_for(request)
    auth.require_origin(request, runtime)
    auth.rate_limit(runtime, "social", request, "link", maximum=8)
    tables = runtime.schema
    key = auth.digest(runtime, "link", form.challenge)
    try:
        with runtime.transaction(write=True) as db:
            core = auth.require_session(db, request, runtime, "core", role="creator")
            core = auth.lookup(db, runtime, "core", core["id"], lock=True)
            if not auth.live(core):
                raise HTTPException(401, "Sign in to continue.")
            social = auth.require_session(db, request, runtime, "social", role="creator", write=True)
            row = db.execute(select(tables.challenges).where(tables.challenges.c.digest == key)
                             .with_for_update()).mappings().one_or_none()
            if (not row or row["used_at"] is not None or row["expires_at"] <= auth.now()
                or (row["core_session_id"], row["social_session_id"], row["core_account_id"], row["social_account_id"])
                != (core["id"], social["id"], core["account_id"], social["account_id"])):
                raise HTTPException(403, "Link authorization is invalid, expired or already used.")
            assert_owner(db, tables, social, row["creator_id"])
            from backend.services.demo_onboarding import check_binding
            check_binding(db, row["creator_id"], core["account_id"])
            db.execute(insert(tables.links).values(id=str(uuid4()), creator_id=row["creator_id"],
                core_account_id=core["account_id"], social_account_id=social["account_id"], created_at=auth.now()))
            db.execute(update(tables.challenges).where(tables.challenges.c.digest == key).values(used_at=auth.now()))
    except IntegrityError:
        raise HTTPException(409, "The profile already has a linked owner.") from None
    return {"creator_id": row["creator_id"], "monitoring": False}


class DeclaredProfile(BaseModel):
    model_config = {"extra": "forbid", "str_strip_whitespace": True}
    niche: str = Field(min_length=1, max_length=80)
    secondary: list[str] = Field(max_length=8)
    interests: list[str] = Field(max_length=12)


@router.put("/demo/creators/{creator_id}/profile")
def edit_demo_profile(creator_id: int, form: DeclaredProfile, request: Request, response: Response):
    """Only the verified social owner can declare interests on a local registration."""
    from backend.database.audience_runtime import isolated_path
    from backend.services.monitoring import live_links
    runtime = runtime_for(request)
    if (not runtime.loopback_http or runtime.engine.dialect.name != "sqlite" or
            not request.client or request.client.host not in {"127.0.0.1", "::1"}):
        raise HTTPException(403, "Local demo only.")
    auth.require_origin(request, runtime)
    if any(not value or len(value) > 80 or not value.isprintable()
           for value in [form.niche, *form.secondary, *form.interests]):
        raise HTTPException(422, "Use short printable interest labels.")
    bio = ("Local DealSense demonstration creator. Self-declared niches: " +
           ", ".join([form.niche, *form.secondary]) + ". Content interests: " +
           ", ".join(form.interests) + ".")
    response.headers["Cache-Control"] = "no-store"
    path = isolated_path(runtime.engine.url.database).with_name("core.sqlite")
    with runtime.engine.connect() as db:
        # Discard the attached connection after the atomic paired update.
        try:
            if not path.is_file():
                raise HTTPException(409, "Marketplace unavailable.")
            db.exec_driver_sql("ATTACH DATABASE ? AS marketplace", (str(path),))
            for schema in ("main", "marketplace"):
                if db.exec_driver_sql(f"PRAGMA {schema}.journal_mode").scalar() != "delete":
                    raise HTTPException(409, "Rollback journals required.")
            db.exec_driver_sql("BEGIN IMMEDIATE")
            user = auth.require_session(db, request, runtime, "social", role="creator", write=True)
            assert_owner(db, runtime.schema, user, creator_id)
            link = db.execute(live_links(runtime.monitoring).where(
                runtime.schema.links.c.creator_id == creator_id)).mappings().first()
            if not link or not db.exec_driver_sql("""SELECT 1 FROM demo_creator_registrations
                    WHERE creator_id=? AND core_account_id=? AND social_account_id=?""",
                    (creator_id, link["core_account_id"], user["account_id"])).first():
                raise HTTPException(403, "Linked local registration required.")
            profile = db.exec_driver_sql("""UPDATE sim_creators SET niche=?,bio=?
                WHERE id=? AND data_source='local_demo_registration' AND handle=?""",
                (form.niche, bio, creator_id, link["handle"]))
            listing = db.exec_driver_sql("""UPDATE marketplace.creator_promotion_listings SET niche=?
                WHERE sim_creator_id=? AND creator_handle=?""", (form.niche, creator_id, link["handle"]))
            if profile.rowcount != 1 or listing.rowcount != 1:
                raise HTTPException(409, "Matching marketplace listing required.")
            db.commit()
        finally:
            db.rollback()
            db.invalidate()
    return {"creator_id": creator_id, "self_declared": form.model_dump()}
