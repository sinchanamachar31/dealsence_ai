
"""Owner-terminal verification of consent and ingestion on a fresh disposable PostgreSQL target."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import getpass
import json
import os
from pathlib import Path
import re
import secrets
import tempfile
from threading import Event
from traceback import extract_tb
from uuid import uuid4
import warnings

from sqlalchemy import URL, func, select, text
from sqlalchemy.exc import DBAPIError

from backend.api.audience_social import log_event
from backend.database.audience_runtime import AudienceRuntime
from backend.database.foundation_import import import_sources, load_sources, reconcile
from backend.database.monitoring_schema import MARKER, REVISION
from backend.database.postgres_foundation import assert_target, current_revision, migrate
from backend.scripts.prepare_audience_demo import provision_creator, seed
from backend.scripts.validate_postgres_foundation import catalog, engine, genuine_terminal, provision
from backend.services import monitoring as gate, observation_worker as worker
from backend.services.audience_auth import add_account


def ensure(condition):
    if not condition:
        raise RuntimeError("Monitoring verification assertion failed.")


def create_source(db, schema, actor, content, creator, body):
    cid = str(uuid4())
    timestamp = gate.now()
    db.execute(schema.comments.insert().values(id=cid, content_id=content, account_id=actor,
        current_revision=1, created_at=timestamp))
    db.execute(schema.revisions.insert().values(comment_id=cid, revision=1, body=body, created_at=timestamp))
    log_event(db, schema, "comment_created", actor, creator, content=content, comment=cid, revision=1)
    return cid


def live_writes(runtime, schema):
    source = schema.source
    social_name = provision_creator(runtime, 3, secrets.token_urlsafe(24))
    with runtime.transaction(write=True) as db:
        social = db.scalar(select(source.accounts["social"].c.id).where(source.accounts["social"].c.username == social_name))
        actor = db.scalar(select(source.personas.c.account_id).limit(1))
        core = add_account(db, runtime, "core", "ds03b.rehearsal", "creator")
        link_id = str(uuid4())
        db.execute(source.links.insert().values(id=link_id, creator_id=3,
            core_account_id=core, social_account_id=social, created_at=gate.now()))
        link = gate.require_link(db, schema, link_id, "core", core)
        pending = gate.submit(db, schema, link, core, gate.READ_SCOPES, 0)
    worker.tick(runtime, schema)
    with runtime.transaction(write=True) as db:
        ensure(db.scalar(select(func.count()).select_from(schema.observations)) == 0)
        link = gate.require_link(db, schema, link_id, "social", social)
        grant = gate.decide(db, schema, link, pending, social, True, 0)
        start = db.scalar(select(schema.grants.c.starts_at).where(schema.grants.c.id == grant))
    import time
    time.sleep(max(0, start - gate.now()))
    with runtime.transaction(write=True) as db:
        cid = create_source(db, source, actor, 24, 3, "Disposable chai comment")
    worker.dispatch(runtime, schema)
    worker.dispatch(runtime, schema)
    old = worker.claim(runtime, schema)
    ensure(old and worker.begin_work(runtime, schema, old))
    with runtime.transaction(write=True) as db:
        db.execute(schema.jobs.update().where(schema.jobs.c.id == old["id"]).values(lease_until=0))
    new = worker.claim(runtime, schema)
    ensure(new and new["epoch"] > old["epoch"])
    ensure(not worker.finish(runtime, schema, old, True))
    ensure(worker.finish(runtime, schema, new, worker.begin_work(runtime, schema, new)))
    with runtime.transaction() as db:
        before = gate.current_observations(db, schema, core, grant)
        ensure(len(before) == 1 and before[0]["comment_key"] == cid and before[0]["author_id"] is None)

    with runtime.transaction(write=True) as db:
        gate.lock_creator(db, source, 3)
        db.execute(source.revisions.insert().values(comment_id=cid, revision=2, body="corrected copy", created_at=gate.now()))
        db.execute(source.comments.update().where(source.comments.c.id == cid).values(current_revision=2))
        log_event(db, source, "comment_edited", actor, 3, content=24, comment=cid, revision=2)
    worker.dispatch(runtime, schema)
    lease = worker.claim(runtime, schema)
    ensure(lease is not None)
    started, revoked = Event(), Event()
    def late_publish():
        ensure(worker.begin_work(runtime, schema, lease))
        started.set()
        ensure(revoked.wait(15))
        return worker.finish(runtime, schema, lease, True)

    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(late_publish)
        try:
            ensure(started.wait(15))
            with runtime.transaction(write=True) as db:
                link = gate.require_link(db, schema, link_id, "social", social)
                gate.close_grant(db, schema, link, gate.open_grant(db, schema, link_id), "revoked", social)
        finally:
            revoked.set()
        ensure(future.result(timeout=15) is False)
    worker.sweep(runtime, schema)
    with runtime.transaction() as db:
        ensure(gate.current_observations(db, schema, core, grant) == [])
        ensure(db.scalar(select(func.count()).select_from(schema.observations).where(
            schema.observations.c.body.is_not(None))) == 0)
        ensure(db.scalar(select(func.count()).select_from(schema.receipts)) == 2)


def run(maintenance, evidence):
    sources = load_sources()
    with maintenance.connect() as db:
        before = catalog(db)
    target_name = "dealsense_ds02f3_test_" + datetime.now(timezone.utc).strftime("%Y%m%dt%H%M%Sz_") + uuid4().hex[:8]
    evidence.update(stage="disposable provisioning", disposable_database=target_name)
    target, roles = provision(maintenance, target_name)
    try:
        runtime = AudienceRuntime(target, secrets.token_bytes(32), ["http://127.0.0.1:3305"], loopback_http=True)
        evidence["stage"] = "baseline import and revision chain"
        with target.begin() as db:
            assert_target(db)
            migrate(db)
            original = import_sources(db, sources)["verification"]
            db.exec_driver_sql("COMMENT ON SCHEMA dealsense_core IS 'DealSense DS-03A disposable verification'")
            migrate(db, revision="ds03a_0002")
        ensure(seed(runtime) == 1000)
        evidence["stage"] = "consent and ingestion migration"
        with target.begin() as db:
            db.exec_driver_sql(f"COMMENT ON SCHEMA dealsense_core IS '{MARKER}'")
            migrate(db, revision=REVISION)
            ensure(current_revision(db) == REVISION and runtime.monitoring.installed(db))
            for role in ("social","core","audit"):
                for table in ("instagram_sim.monitoring_grants","dealsense_core.authorized_comment_observations",
                              "dealsense_core.observation_jobs","instagram_sim.simulator_personas"):
                    ensure(not db.scalar(text("SELECT has_table_privilege(:role,:table,'SELECT')"),
                                         {"role": roles[role], "table": table}))
        evidence["stage"] = "transactional ingestion and concurrent revocation"
        live_writes(runtime, runtime.monitoring)
        with target.connect() as db:
            ensure(reconcile(db, sources[0]) == original)
            ensure(db.scalar(select(func.count()).select_from(runtime.schema.personas)) == 1000)
        with maintenance.connect() as db:
            ensure(catalog(db) == before | {target_name})
        evidence.update(stage="complete", revision=REVISION, foundation_preserved=True,
                        isolation_verified=True, durable_ingestion=True, revocation_fenced=True, audience_preserved=1000)
    finally:
        target.dispose()


def main():
    if not genuine_terminal():
        print("Use a regular local Windows PowerShell terminal for secure input.")
        return 2
    role = input("Authorized local PostgreSQL maintenance role [postgres]: ").strip() or "postgres"
    if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,62}", role):
        print("Invalid role. No connection attempted.")
        return 2
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        try:
            password = getpass.getpass("PostgreSQL password (hidden): ")
        except (getpass.GetPassWarning, EOFError):
            print("Secure input unavailable. No connection attempted.")
            return 2
    if not password:
        print("No password entered. No connection attempted.")
        return 2
    folder = Path(tempfile.mkdtemp(prefix="dealsense-ds03b04-postgres-"))
    for name in tuple(os.environ):
        if name.upper().startswith("PG"):
            os.environ.pop(name)
    os.environ["PGPASSFILE"] = str(folder / "unused-passfile")
    maintenance = engine(URL.create("postgresql+psycopg2", username=role, password=password,
        host="127.0.0.1", port=5432, database="postgres"))
    del password
    result = {"status": "failed", "stage": "connect"}
    try:
        run(maintenance, result)
        result["status"] = "passed"
    except (Exception, KeyboardInterrupt) as error:
        inner = error.orig if isinstance(error, DBAPIError) else error
        result["failure"] = {"type": type(inner).__name__, "sqlstate": getattr(inner, "pgcode", None),
            "frames": [{"file": Path(frame.filename).name, "function": frame.name, "line": frame.lineno}
                       for frame in extract_tb(error.__traceback__) if frame.filename.endswith(
                           ("verify_postgres_monitoring.py","ds03b04_0003.py","monitoring.py","observation_worker.py"))]}
    finally:
        maintenance.dispose()
        path = folder / "result.json"
        with path.open("x", encoding="utf-8") as stream:
            json.dump(result, stream, indent=2)
    print("Sanitized DS-03B DS-04 result", result["status"], "stage", result["stage"])
    print("Result file", path)
    return 0 if result["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
