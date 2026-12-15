
"""Session auth shared by two audiences with independent keys, cookies and storage."""
import hashlib
import hmac
import secrets
import time
from uuid import uuid4

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import HTTPException
from jose import JWTError, jwt
from sqlalchemy import delete, insert, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from backend.services.username_registry import normalize_username

ACCESS_SECONDS = 900
IDLE_SECONDS = 86400
SESSION_SECONDS = 7 * IDLE_SECONDS
ISSUER = "dealsense-auth"
PASSWORDS = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=2)


def now():
    return int(time.time())


def username(raw):
    key = normalize_username(raw)
    if not key:
        raise HTTPException(422, "Use 1–30 letters, digits, periods or underscores for the username.")
    return key


def require_origin(request, runtime):
    if (request.headers.get("origin") not in runtime.origins
        or request.headers.get("x-dealsense-intent") != "account-action"
        or (runtime.loopback_http and request.url.hostname not in {"127.0.0.1", "::1", "localhost"})
        or (not runtime.loopback_http and request.url.scheme != "https")):
        raise HTTPException(403, "Request origin or transport is not allowed.")


def key(runtime, scope):
    return hmac.digest(runtime.secret, f"dealsense:{scope}".encode(), "sha256")


def digest(runtime, scope, value):
    return hmac.new(key(runtime, scope), value.encode(), hashlib.sha256).hexdigest()


def credentials(raw):
    if not 12 <= len(raw) <= 128:
        raise HTTPException(422, "Password must be between 12 and 128 characters.")
    return PASSWORDS.hash(raw)


def verify(verifier, raw):
    try:
        return bool(verifier) and PASSWORDS.verify(verifier, raw)
    except (VerificationError, InvalidHashError):
        return False


def rate_limit(runtime, platform, request, action, identity="", maximum=15):
    table = runtime.schema.rate_limits[platform]
    address = request.client.host if request.client else "unknown"
    window = now() // 60
    builder = pg_insert if runtime.engine.dialect.name == "postgresql" else sqlite_insert
    signals = [(f"{action}:ip:{address}", maximum * 3)]
    if identity:
        signals.append((f"{action}:subject:{identity}", maximum))
    with runtime.transaction(write=True) as db:
        db.execute(delete(table).where(table.c.window < window - 2))
        denied = False
        for value, limit in signals:
            command = builder(table).values(key=digest(runtime, "rate:" + platform, value), window=window, count=1)
            count = db.execute(command.on_conflict_do_update(
                index_elements=[table.c.key, table.c.window], set_={"count": table.c.count + 1}
            ).returning(table.c.count)).scalar_one()
            denied |= count > limit
    if denied:
        raise HTTPException(429, "Too many requests. Try again shortly.", headers={"Retry-After": "60"})


def cookie_name(runtime, platform, kind):
    return ("" if runtime.loopback_http else "__Host-") + f"ds_{'local_' if runtime.loopback_http else ''}{platform}_{kind}"


def cookie(response, runtime, platform, kind, value, seconds):
    response.set_cookie(cookie_name(runtime, platform, kind), value, max_age=seconds,
                        path="/", secure=not runtime.loopback_http, httponly=True, samesite="strict")


def lookup(db, runtime, platform, session_id, *, lock=False):
    sessions, accounts = runtime.schema.sessions[platform], runtime.schema.accounts[platform]
    query = select(sessions, accounts.c.role, accounts.c.username, accounts.c.active).join(
        accounts, accounts.c.id == sessions.c.account_id).where(sessions.c.id == session_id)
    if lock:
        query = query.with_for_update()
    return db.execute(query).mappings().one_or_none()


def live(session):
    timestamp = now()
    return (session and session["active"] and session["revoked_at"] is None
            and session["expires_at"] > timestamp and session["seen_at"] + IDLE_SECONDS > timestamp)


def require_session(db, request, runtime, platform, *, write=False, role=None):
    encoded = request.cookies.get(cookie_name(runtime, platform, "access"), "")
    try:
        claims = jwt.decode(encoded, key(runtime, "access:" + platform), algorithms=["HS256"],
                            audience=platform, issuer=ISSUER,
                            options={"require_exp": True, "require_iat": True, "require_sub": True,
                                     "require_aud": True, "require_iss": True})
        sid = claims["sid"]
    except (JWTError, KeyError):
        raise HTTPException(401, "Sign in to continue.") from None
    session = lookup(db, runtime, platform, sid, lock=write)
    if not live(session) or claims["sub"] != session["account_id"]:
        raise HTTPException(401, "Sign in to continue.")
    expected = request.headers.get("x-dealsense-account")
    if runtime.platform_origins and expected and expected != session["account_id"]:
        raise HTTPException(409, "Your account changed. Sign in or reload before continuing.")
    if role and session["role"] != role:
        raise HTTPException(403, "This account cannot perform that action.")
    if write:
        check_csrf(request, runtime, platform, session)
    return session


def csrf(runtime, platform, session):
    return digest(runtime, "csrf:" + platform, session["id"] + ":" + session["csrf_nonce"])


def check_csrf(request, runtime, platform, session):
    require_origin(request, runtime)
    if not hmac.compare_digest(request.headers.get("x-csrf-token", "").encode(),
                               csrf(runtime, platform, session).encode()):
        raise HTTPException(403, "The session security check failed.")


def public(runtime, platform, session):
    return {"id": session["account_id"], "username": session["username"], "role": session["role"],
            "csrf": csrf(runtime, platform, session)}


def issue(response, runtime, platform, session, refresh):
    timestamp = now()
    access = jwt.encode({"iss": ISSUER, "aud": platform, "sub": session["account_id"], "sid": session["id"],
                         "iat": timestamp, "exp": min(timestamp + ACCESS_SECONDS, session["expires_at"])},
                        key(runtime, "access:" + platform), algorithm="HS256", headers={"kid": platform + "-1"})
    cookie(response, runtime, platform, "access", access, ACCESS_SECONDS)
    cookie(response, runtime, platform, "refresh", refresh, min(IDLE_SECONDS, session["expires_at"] - timestamp))
    response.headers["Cache-Control"] = "no-store"
    return public(runtime, platform, session)


def create_session(db, runtime, platform, account_id):
    sessions = runtime.schema.sessions[platform]
    timestamp, sid, refresh = now(), str(uuid4()), secrets.token_urlsafe(32)
    db.execute(insert(sessions).values(id=sid, account_id=account_id,
        refresh_digest=digest(runtime, "refresh:" + platform, refresh), csrf_nonce=secrets.token_hex(32),
        created_at=timestamp, seen_at=timestamp, expires_at=timestamp + SESSION_SECONDS))
    return lookup(db, runtime, platform, sid), refresh


def refresh_session(db, request, runtime, platform, *, lock=False):
    tables = runtime.schema
    token = request.cookies.get(cookie_name(runtime, platform, "refresh"), "")
    if not token:
        raise HTTPException(401, "Sign in to continue.")
    presented = digest(runtime, "refresh:" + platform, token)
    sessions, used = tables.sessions[platform], tables.refresh_uses[platform]
    sid = db.scalar(select(sessions.c.id).where(sessions.c.refresh_digest == presented))
    if sid is None:
        sid = db.scalar(select(used.c.session_id).where(used.c.digest == presented))
    session = lookup(db, runtime, platform, sid, lock=lock) if sid else None
    if not live(session):
        raise HTTPException(401, "Sign in to continue.")
    return session, presented


def rotate(db, request, runtime, platform):
    session, presented = refresh_session(db, request, runtime, platform, lock=True)
    check_csrf(request, runtime, platform, session)
    table = runtime.schema.sessions[platform]
    timestamp = now()
    if not hmac.compare_digest(session["refresh_digest"], presented):
        db.execute(update(table).where(table.c.id == session["id"]).values(revoked_at=timestamp))
        return None
    refresh = secrets.token_urlsafe(32)
    db.execute(insert(runtime.schema.refresh_uses[platform]).values(
        digest=presented, session_id=session["id"], consumed_at=timestamp))
    db.execute(update(table).where(table.c.id == session["id"]).values(seen_at=timestamp,
        refresh_digest=digest(runtime, "refresh:" + platform, refresh)))
    return session, refresh


def add_account(db, runtime, platform, name, role, verifier=None, *, account_id=None):
    account_id = account_id or str(uuid4())
    tables = runtime.schema
    if platform == "social" and role == "audience":
        if db.scalar(select(tables.legacy_claims.c.username_key).where(tables.legacy_claims.c.username_key == name)):
            raise HTTPException(409, "That username is unavailable.")
    db.execute(insert(tables.accounts[platform]).values(id=account_id, username=name, role=role, created_at=now()))
    if platform == "social" and role == "audience":
        db.execute(insert(tables.claims).values(username_key=name, account_id=account_id))
    if verifier:
        db.execute(insert(tables.credentials[platform]).values(account_id=account_id, verifier=verifier))
    return account_id
