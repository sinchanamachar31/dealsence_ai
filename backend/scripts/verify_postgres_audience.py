
"""Owner-terminal DS-03A migration and write rehearsal in a new disposable target."""
from datetime import datetime, timezone
import getpass
import json
import os
from pathlib import Path
import re
import secrets
import tempfile
from traceback import extract_tb
from uuid import uuid4
import warnings

from sqlalchemy import URL, select, text
from sqlalchemy.exc import DBAPIError, IntegrityError

from backend.database.audience_runtime import AudienceRuntime
from backend.database.foundation_import import import_sources, load_sources, reconcile
from backend.database.postgres_foundation import assert_target, current_revision, migrate, quote
from backend.scripts.prepare_audience_demo import provision_creator, seed
from backend.scripts.validate_postgres_foundation import catalog, engine, genuine_terminal, provision
from backend.services.audience_auth import add_account, credentials
from backend.api.audience_social import log_event

REVISION = "ds03a_0002"
MARKER = "DealSense DS-03A disposable verification"


def rejected(db, statement):
    try:
        with db.begin_nested():
            db.execute(statement)
    except IntegrityError:
        return
    raise RuntimeError("Expected database constraint did not reject the write.")


def run(maintenance, evidence):
    sources = load_sources()
    with maintenance.connect() as connection:
        before_inventory = catalog(connection)
    name = "dealsense_ds02f3_test_" + datetime.now(timezone.utc).strftime("%Y%m%dt%H%M%Sz_") + uuid4().hex[:8]
    evidence.update(stage="provision", disposable_database=name)
    target, roles = provision(maintenance, name)
    try:
        evidence["stage"] = "foundation import"
        with target.begin() as db:
            assert_target(db)
            migrate(db)
            baseline = import_sources(db, sources)["verification"]
            counts = {key: baseline[key]["count"] for key in ("creator_profiles", "username_claims", "content", "comments")}
            if counts != {"creator_profiles": 120, "username_claims": 355, "content": 349, "comments": 938}:
                raise RuntimeError("The imported historical record inventory differs.")
            if db.scalar(text("SELECT count(*) FROM instagram_sim.creator_profiles WHERE is_active")) != 100:
                raise RuntimeError("Active creator inventory differs.")
            db.exec_driver_sql(f"COMMENT ON SCHEMA dealsense_core IS '{MARKER}'")
        evidence["stage"] = "milestone migration"
        with target.begin() as db:
            migrate(db, revision=REVISION)
            if current_revision(db) != REVISION or reconcile(db, sources[0]) != baseline:
                raise RuntimeError("The migrated revision or historical rows differ.")
            for capability in ("social", "core", "audit"):
                for table in ("instagram_sim.simulator_personas", "instagram_sim.social_credentials",
                              "dealsense_core.core_credentials", "instagram_sim.social_outbox"):
                    if db.scalar(text("SELECT has_table_privilege(:role, :table, 'SELECT')"),
                                 {"role": roles[capability], "table": table}):
                        raise RuntimeError("A pre-existing read capability can see new private data.")
        with target.begin() as db:
            db.exec_driver_sql("SET TRANSACTION READ ONLY")
            db.exec_driver_sql(f"SET LOCAL ROLE {quote(db, roles['social'])}")
            if db.scalar(text("SHOW transaction_read_only")) != "on":
                raise RuntimeError("The foundation capability did not remain read-only.")
        evidence["stage"] = "disposable writes"
        # Maintenance credentials are for this disposable rehearsal only. Application
        # PostgreSQL compatibility sessions never receive the maintenance connection.
        runtime = AudienceRuntime(target, secrets.token_bytes(32), ["http://127.0.0.1:3304"], loopback_http=True)
        if seed(runtime) != 1000 or seed(runtime) != 1000:
            raise RuntimeError("Audience seed is not idempotent.")
        social_name = provision_creator(runtime, 3, secrets.token_urlsafe(24))
        tables = runtime.schema
        with runtime.transaction(write=True) as db:
            account_id = db.scalar(select(tables.accounts["social"].c.id).where(
                tables.accounts["social"].c.username == social_name))
            core_id = add_account(db, runtime, "core", "verification.creator", "creator",
                                  credentials(secrets.token_urlsafe(24)))
            db.execute(tables.likes.insert().values(account_id=account_id, content_id=24, created_at=1))
            rejected(db, tables.likes.insert().values(account_id=account_id, content_id=24, created_at=2))
            rejected(db, tables.saves.insert().values(account_id=account_id, content_id=-1, created_at=2))
            rejected(db, tables.claims.insert().values(username_key=social_name, account_id=account_id))
            db.execute(tables.links.insert().values(id=str(uuid4()), creator_id=3,
                core_account_id=core_id, social_account_id=account_id, created_at=1))
            rejected(db, tables.links.insert().values(id=str(uuid4()), creator_id=3,
                core_account_id=core_id, social_account_id=account_id, created_at=2))
            comment = str(uuid4())
            db.execute(tables.comments.insert().values(id=comment, content_id=24,
                account_id=account_id, current_revision=1, created_at=1))
            db.execute(tables.revisions.insert().values(comment_id=comment, revision=1,
                body="Disposable verification comment", created_at=1))
            log_event(db, tables, "comment_created", account_id, 3, content=24, comment=comment, revision=1)
        with target.connect() as db:
            if reconcile(db, sources[0]) != baseline:
                raise RuntimeError("Foundation data changed during native writes.")
        with maintenance.connect() as db:
            if catalog(db) != before_inventory | {name}:
                raise RuntimeError("Database inventory differs beyond the new disposable target.")
        evidence.update(stage="complete", revision=REVISION, audience=1000, historical_counts=counts,
                        foundation_preserved=True, isolation_verified=True)
    finally:
        target.dispose()


def main():
    if not genuine_terminal():
        print("Use a regular local Windows PowerShell terminal for secure input.")
        return 2
    role = input("Authorized local PostgreSQL maintenance role [postgres]: ").strip() or "postgres"
    if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,62}", role):
        print("Invalid role. No connection was attempted.")
        return 2
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        try:
            password = getpass.getpass("PostgreSQL password (hidden): ")
        except (getpass.GetPassWarning, EOFError):
            print("Secure input unavailable. No connection was attempted.")
            return 2
    if not password:
        print("No password entered. No connection was attempted.")
        return 2
    folder = Path(tempfile.mkdtemp(prefix="dealsense-ds03a-postgres-"))
    for name in tuple(os.environ):
        if name.upper().startswith("PG"):
            os.environ.pop(name)
    os.environ["PGPASSFILE"] = str(folder / "unused-passfile")
    maintenance = engine(URL.create("postgresql+psycopg2", username=role, password=password,
                                    host="127.0.0.1", port=5432, database="postgres"))
    del password
    evidence = {"status": "failed", "stage": "connect"}
    try:
        run(maintenance, evidence)
        evidence["status"] = "passed"
    except (Exception, KeyboardInterrupt) as error:
        inner = error.orig if isinstance(error, DBAPIError) else error
        evidence["failure"] = {"type": type(inner).__name__, "sqlstate": getattr(inner, "pgcode", None),
            "frames": [{"file": Path(frame.filename).name, "function": frame.name, "line": frame.lineno}
                       for frame in extract_tb(error.__traceback__) if frame.filename.endswith(
                           ("verify_postgres_audience.py", "ds03a_0002.py", "audience_schema.py"))]}
    finally:
        maintenance.dispose()
        output = folder / "result.json"
        with output.open("x", encoding="utf-8") as result:
            json.dump(evidence, result, indent=2)
    print("Sanitized DS-03A result", evidence["status"], "stage", evidence["stage"])
    print("Result file", output)
    return 0 if evidence["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
