"""Owner-terminal runner for the only two authorized disposable PostgreSQL targets."""
from contextlib import closing
from datetime import datetime, timezone
import getpass
import json
import os
from pathlib import Path
import re
import sqlite3
import sys
from uuid import uuid4
import warnings
from traceback import extract_tb

from sqlalchemy import URL, create_engine
from sqlalchemy.exc import DBAPIError
from sqlalchemy.pool import NullPool

from backend.database.foundation_checks import (
    concurrent_claim, invariant_checks, must_reject, role_checks, schema_checks, sql,
)
from backend.database.foundation_import import (
    APPROVED_HASHES, APPROVED_MARKER, SOURCE_DIR, digest, import_sources, load_sources, utc,
)
from backend.database.postgres_foundation import (
    FOUNDATION, MARKER, REVISION, assert_target, current_revision, migrate, quote, target_roles,
)

PROTECTED = {"dealsense_core_db", "dealsense_sim_db", "postgres", "template0", "template1"}
STAGE = Path(os.environ["TEMP"]) / "dealsense-DS02F3B-R-32e182f"
RESULT = STAGE / "postgres_validation.json"
RESERVATION = STAGE / "owner_run.started"


def genuine_terminal():
    if os.name != "nt" or not sys.stdin.isatty() or not sys.stderr.isatty():
        return False
    import ctypes
    from ctypes import wintypes
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.GetStdHandle.argtypes = [wintypes.DWORD]
    kernel.GetStdHandle.restype = wintypes.HANDLE
    kernel.GetConsoleMode.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
    kernel.GetConsoleMode.restype = wintypes.BOOL
    mode = wintypes.DWORD()
    return bool(kernel.GetConsoleMode(kernel.GetStdHandle(wintypes.DWORD(-10)), ctypes.byref(mode)))


def engine(url):
    return create_engine(url, poolclass=NullPool, hide_parameters=True,
                         connect_args={"connect_timeout": 5, "application_name": "ds02f3b-r-foundation",
                                       "options": "-c statement_timeout=25000 -c lock_timeout=8000 -c timezone=UTC"})


def catalog(connection):
    return set(sql(connection, "SELECT datname FROM pg_catalog.pg_database").scalars())


def provision(maintenance, name, *, rehearsal=False, empty_restore=False):
    roles = target_roles(name)
    with maintenance.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
        if name in catalog(conn) or set(roles.values()).intersection(sql(conn, "SELECT rolname FROM pg_roles").scalars()):
            raise RuntimeError("Disposable database or role names collide.")
        q = lambda identifier: quote(conn, identifier)
        for role in roles.values():
            sql(conn, f"CREATE ROLE {q(role)} NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS")
        for key in ("social_owner", "core_owner"):
            sql(conn, f"GRANT {q(roles[key])} TO {q(roles['migration'])}")
        sql(conn, f"CREATE DATABASE {q(name)} WITH OWNER {q(roles['migration'])} TEMPLATE template0 ENCODING 'UTF8'")
        # The marker consists only of validated generated characters and a fixed prefix.
        sql(conn, f"COMMENT ON DATABASE {q(name)} IS '{MARKER + name}'")
        sql(conn, f"REVOKE ALL ON DATABASE {q(name)} FROM PUBLIC")
        for key in ("migration", "social", "core", "audit"):
            sql(conn, f"GRANT CONNECT ON DATABASE {q(name)} TO {q(roles[key])}")
    target = engine(maintenance.url.set(database=name))
    with target.begin() as conn:
        assert_target(conn)
        sql(conn, "REVOKE ALL ON SCHEMA public FROM PUBLIC")
        if empty_restore:
            return target, roles
        for schema, key in (("instagram_sim", "social_owner"), ("dealsense_core", "core_owner")):
            sql(conn, f"CREATE SCHEMA {q(schema)} AUTHORIZATION {q(roles[key])}")
            sql(conn, f"REVOKE ALL ON SCHEMA {q(schema)} FROM PUBLIC")
        if rehearsal:
            sql(conn, "COMMENT ON SCHEMA dealsense_core IS 'DS-02F.3B-R downgrade rehearsal only'")
    return target, roles


def fixture_sources():
    path = STAGE / "core_business_fixture.db"
    if path.exists():
        raise RuntimeError("The isolated business fixture already exists.")
    src = SOURCE_DIR / "dealsense_core.dev.db"
    with closing(sqlite3.connect(src.as_uri() + "?mode=ro&immutable=1", uri=True)) as left:
        with closing(sqlite3.connect(path)) as right:
            left.backup(right)
            right.execute("PRAGMA foreign_keys=ON")
            with right:
                right.execute("""INSERT INTO enterprises(id,company_name,industry,target_categories,monthly_budget,created_at)
                    VALUES (808,'Foundation fixture','test','food',1234,'2026-12-01 00:00:00')""")
                right.execute("""INSERT INTO deals_promotions(id,enterprise_id,title,product_name,category,
                    compensation_model,flat_fee,commission_pct,min_demand_score,status,created_at)
                    VALUES (901,808,'Fixture promotion','Fixture product','food','hybrid',10,1,0,'active','2026-12-01 00:00:00')""")
                right.execute("""INSERT INTO creator_promotion_listings(id,sim_creator_id,creator_handle,creator_name,niche,
                    followers,engagement_rate,total_comments_tracked,high_intent_comments,audience_demand_score,
                    promotion_fit_score,recommended_fee,available_for_promo,promotion_status,enterprise_id,promotion_id,updated_at)
                    VALUES (650,1,'@stale.fixture','Stale fixture','food',42,0.1,9,1,1,2,3,1,'available',808,901,'2026-12-01 00:00:00')""")
    return load_sources(path, fixture_hash=digest(path))


def assert_no_app_rows(target):
    with target.connect() as conn:
        names = [(schema, name) for schema, group in FOUNDATION.items() for name in group]
        for schema, table in names:
            assert not sql(conn, f"SELECT EXISTS (SELECT FROM {schema}.{table})").scalar_one()
        pending = sql(conn, """
            SELECT n.nspname,s.relname FROM pg_class s JOIN pg_namespace n ON n.oid=s.relnamespace
            WHERE s.relkind='S' AND n.nspname IN ('dealsense_core','instagram_sim')
        """).all()
        assert len(pending) == 7
        for schema, name in pending:
            q = f"{quote(conn,schema)}.{quote(conn,name)}"
            assert sql(conn, f"SELECT last_value,is_called FROM {q}").one() == (1, False)


def stable_inventory(target):
    with target.connect() as conn:
        return [
            (row[0], row[1], row[2], row[3])
            for row in sql(conn, """
            SELECT n.nspname,c.relname,c.oid,c.relkind
            FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
            WHERE n.nspname IN ('instagram_sim','dealsense_core') ORDER BY 1,2
            """)
        ]


def actual_sequence_probe(target, sequences):
    observed = {}
    # Use the rehearsal target only. nextval consumption survives rollback.
    with target.connect() as conn, conn.begin() as tx:
        roles = assert_target(conn)
        sql(conn, f"SET LOCAL ROLE {quote(conn, roles['migration'])}")
        for table, item in sequences.items():
            value = sql(conn, "SELECT nextval(%s::regclass)", (item["owned_sequence"],)).scalar_one()
            assert value == item["next_id"]
            observed[table] = value
        created = sql(conn, """INSERT INTO dealsense_core.enterprises(company_name)
             VALUES ('rollback-only identity probe') RETURNING id""").scalar_one()
        assert created == observed["enterprises"] + 1
        tx.rollback()
    return observed


def verify_counts(records):
    counts = {name: len(rows) for name, rows in records.items()}
    assert counts == {"creator_profiles": 120, "username_claims": 355, "content": 349, "comments": 938,
                      "comment_revisions": 938, "activity_events": 2, "enterprises": 0,
                      "promotions": 0, "creator_promotion_listings": 0}
    active = [r for r in records["creator_profiles"] if r["is_active"]]
    assert len(active) == 100
    spotlight = [(r["id"], r["display_name"], r["handle"]) for r in
                 sorted((x for x in active if x["spotlight_order"]), key=lambda x:x["spotlight_order"])]
    assert spotlight == [(2,"Kiara Sethi","@kiara.in.daylight"),(4,"Vihaan Kapoor","@vihaan.oneport"),
                         (1,"Maya Narayanan","@mayaspoonful"),(5,"Ishani Hegde","@ishani.keeps"),
                         (3,"Reyansh Malhotra","@rey.roomtorep")]
    creator_for_content = {r["id"]: r["creator_id"] for r in records["content"]}
    by_author = {}
    for item in records["comments"]:
        by_author.setdefault(item["original_handle"], set()).add(creator_for_content[item["content_id"]])
    assert len(by_author) == 357 and sum(len(v)>1 for v in by_author.values()) == 148
    unknown = [r for r in records["content"] if r["timestamp_status"]=="legacy_timezone_unknown"]
    assert len(unknown) == 69 and all(r["published_at"] is None for r in unknown)
    return {"counts": counts, "active": len(active), "archived": 120-len(active), "flagships": spotlight,
            "historical_handle_strings": 357, "repeat_handle_strings": 148, "unresolved_timestamps": 69}


def run(maintenance, evidence, resume=None):
    evidence["stage"] = "authenticated maintenance preflight"
    with maintenance.begin() as conn:
        sql(conn, "SET TRANSACTION READ ONLY")
        server = sql(conn, """SELECT current_setting('server_version') AS version,
            current_setting('listen_addresses') AS listeners,current_setting('password_encryption') AS password_method,
            current_setting('ssl') AS ssl,current_user AS role,
            (SELECT rolsuper FROM pg_roles WHERE rolname=current_user) AS provisioning_role""").mappings().one()
        before = catalog(conn)
        assert server["version"] == "19.0" and server["listeners"] == "127.0.0.1,::1"
        assert server["password_method"] == "scram-sha-256" and server["ssl"] == "off"
        assert server["provisioning_role"] and PROTECTED <= before and "dealsense" not in before
        evidence["maintenance_preflight"] = dict(server)
        evidence["database_names_before"] = sorted(before)
    source = load_sources()
    evidence["expected_source"] = verify_counts(source[0])
    assert utc("2026-01-01T04:00:00+04:00", confirmed_naive_utc=False).hour == 0
    if resume is None:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dt%H%M%Sz")
        primary_name, trial_name = [f"dealsense_ds02f3_test_{stamp}_{uuid4().hex[:8]}" for _ in range(2)]
        evidence["targets"] = {"foundation": primary_name, "rehearsal": trial_name}
        evidence["stage"] = "disposable provisioning"
        primary, owners = provision(maintenance, primary_name)
        trial, trial_owners = provision(maintenance, trial_name, rehearsal=True)
    else:
        primary_name = resume["targets"]["foundation"]
        trial_name = resume["targets"]["rehearsal"]
        evidence["targets"] = dict(resume["targets"])
        evidence["initial_provisioning_catalog"] = resume["database_names_before"]
        if before != set(resume["database_names_before"]) | {primary_name, trial_name}:
            raise RuntimeError("The existing disposable namespace or protected catalog changed.")
        owners, trial_owners = target_roles(primary_name), target_roles(trial_name)
        if resume["target_roles"] != {"foundation": owners, "rehearsal": trial_owners}:
            raise RuntimeError("The earlier disposable role evidence does not match.")
        primary = engine(maintenance.url.set(database=primary_name))
        trial = engine(maintenance.url.set(database=trial_name))
    evidence["target_roles"] = {"foundation": owners, "rehearsal": trial_owners}
    try:
        evidence["stage"] = "foundation Alembic upgrade and schema assertions"
        with primary.begin() as conn:
            migrate(conn)
            assert current_revision(conn) == REVISION
        evidence["schema"] = schema_checks(primary)
        evidence["stage"] = "foundation Alembic repeat without physical changes"
        first = stable_inventory(primary)
        with primary.begin() as conn:
            migrate(conn)
        assert stable_inventory(primary) == first, "Repeated upgrade altered foundation objects."
        evidence["stage"] = "guarded rehearsal state check"
        with trial.begin() as conn:
            assert_target(conn, allow_downgrade=True)
            revision = current_revision(conn)
            if revision == REVISION and resume is not None:
                migrate(conn, downgrade=True)
            elif revision is not None:
                raise RuntimeError("Unexpected rehearsal revision.")
        base_inventory = stable_inventory(trial)
        assert all(row[2] for row in base_inventory)
        assert all(row[1] == "alembic_version" for row in base_inventory if row[3] in ("r", "v", "S")), "Unexpected rehearsal objects at base."
        evidence["stage"] = "rehearsal transactional DDL rollback"

        class ForcedMigrationRollback(Exception):
            pass

        try:
            with trial.begin() as conn:
                migrate(conn)
                assert current_revision(conn) == REVISION
                raise ForcedMigrationRollback()
        except ForcedMigrationRollback:
            pass
        assert stable_inventory(trial) == base_inventory, "Rollback changed the rehearsal base object inventory."
        evidence["stage"] = "rehearsal fresh upgrade"
        with trial.begin() as conn:
            migrate(conn)
        schema_checks(trial)
        evidence["stage"] = "rehearsal downgrade to base"
        with trial.begin() as conn:
            migrate(conn, downgrade=True)
            assert current_revision(conn) is None, "Downgrade did not return to base."
        assert all(row[1] == "alembic_version" for row in stable_inventory(trial) if row[3] in ("r", "v", "S")), "Downgrade left foundation relations."
        evidence["stage"] = "rehearsal re-upgrade"
        with trial.begin() as conn:
            migrate(conn)
        schema_checks(trial)
        evidence["migrations"] = {"revision":REVISION,"fresh":True,"repeat_noop":True,"rollback":True,"downgrade_and_reupgrade":True}
        evidence["stage"] = "import atomicity rehearsal"
        failures = []
        fixture = fixture_sources()
        for field in ("creator_profiles","username_claims","content","comments","comment_revisions","enterprises","final"):
            # Business rollback uses a populated fixture and the same source mapping.
            try:
                with trial.begin() as conn:
                    import_sources(conn, fixture if field in ("enterprises","final") else source, fail_at=field)
            except RuntimeError as fail:
                if str(fail) != "Injected import failure: " + field:
                    raise
            else:
                raise AssertionError("Injected import failure did not occur.")
            assert_no_app_rows(trial)
            failures.append(field)
        evidence["import_rollback"] = failures
        evidence["stage"] = "primary transactional import and idempotency"
        with primary.begin() as conn:
            evidence["import"] = import_sources(conn, source)
        with primary.begin() as conn:
            repeat = import_sources(conn, source)
            assert repeat["repeat"] and repeat["verification"] == evidence["import"]["verification"]
        try:
            with primary.begin() as conn:
                import_sources(conn, fixture)
        except ValueError as failure:
            if "different or incomplete import" not in str(failure):
                raise
        else:
            raise AssertionError("Different source fingerprints were accepted.")
        evidence["import_repeat"] = {"identical_repeat":True,"changed_fingerprint_rejected":True}
        with primary.connect() as conn:
            assert sql(conn, "SELECT legacy_revision,identity_manifest_sha256 FROM dealsense_core.migration_imports").one() == APPROVED_MARKER
            assert sql(conn, "SELECT count(*) FROM instagram_sim.public_foundation_content").scalar_one() == 280
            assert sql(conn, "SELECT count(*) FROM instagram_sim.content WHERE published_at IS NULL AND timestamp_status='legacy_timezone_unknown'").scalar_one() == 69
        evidence["timestamps"] = [
            {"content_id":r["id"],"creator_id":r["creator_id"],"original":r["source_published_at"],
             "status":r["timestamp_status"],"normalized":r["published_at"].isoformat() if r["published_at"] else None,
             "basis":r["timestamp_resolution_basis"] or "Archived fashion seed naive anchor; C2 inconclusive; C3 preserved"}
            for r in source[0]["content"]
        ]
        evidence["stage"] = "protected runtime permissions and integrity"
        evidence["permissions"] = role_checks(primary)
        evidence["invariants"] = invariant_checks(primary, source[0])
        evidence["stage"] = "populated business fixture and identity generators"
        with trial.begin() as conn:
            rehearsal = import_sources(conn, fixture)
        with trial.connect() as conn:
            assert sql(conn, """SELECT sim_creator_id,creator_handle,creator_name,enterprise_id,promotion_id
              FROM dealsense_core.creator_promotion_listings""").one() == (
                1,"@mayaspoonful","Maya Narayanan",808,901
            )
        with trial.begin() as conn:
            must_reject(conn,"UPDATE dealsense_core.creator_promotion_listings SET enterprise_id=999 WHERE id=650",{"23503"})
        evidence["populated_fixture"] = {"reconciliation":rehearsal["verification"],"stale_identity_reconciled":True,
            "sequence_probe":actual_sequence_probe(trial,rehearsal["sequences"])}
        evidence["concurrency"] = concurrent_claim(trial)
        with primary.begin() as conn:
            assert import_sources(conn, source)["repeat"]
        evidence["stage"] = "catalog preservation"
        with maintenance.begin() as conn:
            sql(conn, "SET TRANSACTION READ ONLY")
            after = catalog(conn)
            assert after == before | {primary_name,trial_name}
        evidence["database_names_after"] = sorted(after)
        assert tuple(digest(p) for p in source[3]) == APPROVED_HASHES
        evidence["source_hashes_preserved"] = True
        evidence["stage"] = "complete"
    finally:
        primary.dispose()
        trial.dispose()


def main():
    if not (STAGE / "baseline.json").is_file():
        print("Protected project preflight is missing. No connection attempted.")
        return 2
    if sys.argv[1:] not in ([], ["--resume"]):
        print("Use --resume only for the recorded migration interruption.")
        return 2
    resume = None
    reservation, output = RESERVATION, RESULT
    if sys.argv[1:]:
        if not RESULT.is_file():
            print("No prior run result to resume.")
            return 2
        resume = json.loads(RESULT.read_text(encoding="utf-8"))
        if (resume.get("status") != "failed"
            or resume.get("stage") != "fresh migration and transactional DDL rollback"
            or not resume.get("schema") or set(resume.get("targets",{})) != {"foundation","rehearsal"}):
            print("This resume is limited to the recorded migration-stage interruption.")
            return 2
        reservation = STAGE / "owner_resume_01.started"
        output = STAGE / "postgres_resume_01.json"
    if reservation.exists() or output.exists():
        print("This verification attempt already started. Existing results are preserved.")
        return 2
    if not genuine_terminal():
        print("Run this in a local Windows terminal with secure password entry.")
        return 2
    username = input("Authorized PostgreSQL provisioning role [postgres]: ").strip() or "postgres"
    if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,62}", username):
        print("Invalid provisioning role name. No connection attempted.")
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
    for name in tuple(os.environ):
        if name.upper().startswith("PG"):
            os.environ.pop(name)
    os.environ["PGPASSFILE"] = str(STAGE / "unused-no-credential-file")
    with reservation.open("x", encoding="ascii") as marker:
        marker.write("One owner-authorized foundation run.\n")
    evidence = {"status":"failed","stage":"connect"}
    maintenance = engine(URL.create("postgresql+psycopg2", username=username,
        password=password, host="127.0.0.1", port=5432, database="postgres"))
    del password
    try:
        run(maintenance,evidence,resume=resume)
        evidence["status"] = "passed"
    except (Exception, SystemExit, KeyboardInterrupt) as error:
        frames = [{"file":Path(frame.filename).name,"function":frame.name,"line":frame.lineno}
                  for frame in extract_tb(error.__traceback__) if Path(frame.filename).name in (
                      "validate_postgres_foundation.py","foundation_checks.py","foundation_import.py",
                      "postgres_foundation.py","ds02f3b_0001.py","env.py"
                  )]
        inner = error.orig if isinstance(error,DBAPIError) else error
        evidence["failure"] = {"class":type(inner).__name__,"sqlstate":getattr(inner,"pgcode",None),
                               "stage":evidence["stage"],"frames":frames}
    finally:
        maintenance.dispose()
        with output.open("x",encoding="utf-8",newline="\n") as f:
            json.dump(evidence,f,ensure_ascii=False,indent=2)
    print("Sanitized DS-02F.3B-R result:",evidence["status"],"stage:",evidence["stage"])
    return 0 if evidence["status"]=="passed" else 1


if __name__ == "__main__":
    sys.exit(main())
