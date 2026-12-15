"""Local-only, authenticated extension of the immutable reviewed roster."""
from contextlib import closing
from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy import insert, select
from sqlalchemy.exc import IntegrityError

from backend.database.audience_runtime import isolated_path
from backend.models.sim_models import SimCreator, SimUsername
from backend.scripts.migrate_creator_identity import (
    _check_external_namespace, open_pair, verify_completed_identity,
)
from backend.services import audience_auth as auth


def register(runtime, request, form):
    if (not runtime.loopback_http or runtime.engine.dialect.name != "sqlite" or
            not request.client or request.client.host not in {"127.0.0.1", "::1"}):
        raise HTTPException(403, "Only available in the local demo.")
    path = isolated_path(runtime.engine.url.database)
    auth.require_origin(request, runtime)
    auth.rate_limit(runtime, "core", request, "demo-registration", maximum=5)
    tables = runtime.schema
    with runtime.transaction() as db:
        account = auth.require_session(db, request, runtime, "core", role="creator", write=True)
        verifier = db.scalar(select(tables.credentials["core"].c.verifier).where(
            tables.credentials["core"].c.account_id == account["account_id"]))
    if not auth.verify(verifier, form.core_password):
        raise HTTPException(403, "Creator reauthentication failed.")
    if form.core_password == form.social_password:
        raise HTTPException(422, "Use an independent social password.")
    password = auth.credentials(form.social_password)
    name = auth.username(account["username"])
    try:
        with runtime.transaction(write=True) as db:
            current = auth.require_session(db, request, runtime, "core", role="creator", write=True)
            if current["id"] != account["id"] or current["username"] != name:
                raise HTTPException(403, "Account changed.")
            # The sim writer reservation fences competing claims during preflight.
            with closing(open_pair(path, path.with_name("core.sqlite"), "ro")) as pair:
                if not pair.execute("SELECT 1 FROM sqlite_master WHERE name='demo_creator_registrations'").fetchone():
                    raise HTTPException(409, "Apply demo migration 6 first.")
                verify_completed_identity(pair)
                _check_external_namespace(pair, {name})
                if pair.execute("""SELECT 1 FROM sim_usernames WHERE username_key=?
                    UNION ALL SELECT 1 FROM audience_username_claims WHERE username_key=?
                    UNION ALL SELECT 1 FROM social_accounts WHERE username=?""", (name, name, name)).fetchone():
                    raise HTTPException(409, "Username already reserved.")
            social = auth.add_account(db, runtime, "social", name, "creator", password)
            cid = db.execute(insert(SimCreator.__table__).values(
                handle="@"+name, display_name=form.display_name, niche=form.niche,
                bio="Local DealSense demonstration creator", is_demo_creator=True, is_active=True,
                platform="Instagram", data_source="local_demo_registration",
                follower_count=0, engagement_rate=0, created_at=datetime.now(timezone.utc)
            )).inserted_primary_key[0]
            db.execute(insert(SimUsername.__table__).values(username_key=name, creator_id=cid,
                       canonical=True, provenance="local_demo_registration"))
            db.execute(insert(tables.owners).values(creator_id=cid, account_id=social))
            db.exec_driver_sql("""INSERT INTO demo_creator_registrations
                (creator_id,username,core_account_id,social_account_id,registered_at)
                VALUES (?,?,?,?,?)""", (cid, name, current["account_id"], social, auth.now()))
    except (IntegrityError, ValueError):
        raise HTTPException(409, "Identity conflict or roster validation failure.") from None
    return {"creator_id": cid, "handle": "@"+name, "connected": False}


def check_binding(db, creator_id, core_id):
    if db.dialect.name != "sqlite" or not db.exec_driver_sql(
            "SELECT 1 FROM sqlite_master WHERE name='demo_creator_registrations'").first():
        return
    expected = db.exec_driver_sql("SELECT core_account_id FROM demo_creator_registrations WHERE creator_id=?",
                                  (creator_id,)).scalar()
    if expected is not None and expected != core_id:
        raise HTTPException(403, "This registration belongs to another creator account.")
