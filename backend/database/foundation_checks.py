"""Database-backed acceptance checks for the disposable foundation targets."""
from concurrent.futures import ThreadPoolExecutor
from threading import Event

from sqlalchemy.exc import DBAPIError

from backend.database.postgres_foundation import FOUNDATION, assert_target, quote


class RevertProbe(Exception):
    """Rollback successful adversarial test writes."""


def sql(connection, statement, params=None):
    return connection.exec_driver_sql(statement, params)


def must_reject(connection, statement, states, params=None):
    try:
        with connection.begin_nested():
            sql(connection, statement, params)
            sql(connection, "SET CONSTRAINTS ALL IMMEDIATE")
    except DBAPIError as error:
        if error.orig.pgcode not in states:
            raise
    else:
        raise AssertionError("A rejected foundation invariant unexpectedly succeeded.")


def creator(connection, creator_id, handle):
    sql(connection, """INSERT INTO instagram_sim.creator_profiles(id,handle,display_name)
        VALUES (%s,%s,'Disposable test')""", (creator_id, '@'+handle))
    sql(connection, """INSERT INTO instagram_sim.username_claims(username_key,creator_id,canonical,provenance)
        VALUES (%s,%s,true,'test')""", (handle, creator_id))


def role_checks(engine):
    results = {}
    patterns = {
        "social": ("SELECT count(*) FROM instagram_sim.public_foundation_content",
                   "SELECT login_email FROM instagram_sim.creator_profiles",
                   "SELECT * FROM dealsense_core.promotions"),
        "core": ("SELECT count(*) FROM dealsense_core.foundation_promotions",
                 "SELECT * FROM dealsense_core.creator_promotion_listings",
                 "SELECT * FROM instagram_sim.comments"),
        "audit": ("SELECT count(*) FROM dealsense_core.foundation_import_summary",
                  "SELECT * FROM dealsense_core.migration_imports",
                  "SELECT * FROM instagram_sim.comment_revisions"),
    }
    for kind, (allowed, hidden, other) in patterns.items():
        with engine.begin() as conn:
            roles = assert_target(conn)
            sql(conn, f"SET LOCAL ROLE {quote(conn, roles[kind])}")
            sql(conn, allowed).scalar_one()
            for denial in (hidden, other,
                "CREATE TABLE instagram_sim.forbidden_probe (id int)",
                "CREATE ROLE ds02f3_forbidden_probe",
                "UPDATE dealsense_core.alembic_version SET version_num='illegal'",
                "CREATE SCHEMA unauthorized_foundation_probe",
                "ALTER SCHEMA instagram_sim OWNER TO CURRENT_USER"):
                must_reject(conn, denial, {"42501"})
            flags = sql(conn, "SELECT rolcanlogin, rolcreatedb, rolcreaterole, rolsuper FROM pg_roles WHERE rolname=current_user").one()
            assert flags == (False, False, False, False)
            assert not sql(conn, "SELECT has_database_privilege(current_database(),'TEMP')").scalar_one()
            assert not sql(conn, "SELECT pg_has_role(%s,'MEMBER')", (roles["migration"],)).scalar_one()
            membership = sql(conn, """
                SELECT r.rolname FROM pg_auth_members m
                JOIN pg_roles r ON r.oid=m.member
                WHERE m.roleid=(SELECT oid FROM pg_roles WHERE rolname=current_user)
            """).all()
            assert not membership
            results[kind] = {"view_select": True, "denied_probes": 7, "nologin_no_privileges": True}
    return results


def schema_checks(engine):
    with engine.connect() as conn:
        roles = assert_target(conn)
        found = sql(conn, """
            SELECT n.nspname,c.relname,pg_get_userbyid(c.relowner)
            FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
            WHERE n.nspname IN ('instagram_sim','dealsense_core') AND c.relkind='r'
            ORDER BY 1,2
        """).all()
        expected = {(s,t,roles["social_owner" if s=="instagram_sim" else "core_owner"])
                    for s, names in FOUNDATION.items() for t in names}
        assert set(found) == expected | {("dealsense_core", "alembic_version", roles["migration"])}
        marker = sql(conn, """
            SELECT data_type,is_nullable FROM information_schema.columns
            WHERE table_schema='dealsense_core' AND table_name='migration_imports' AND column_name='legacy_revision'
        """).one()
        assert marker == ("text","NO")
        cols = sql(conn, """
            SELECT table_schema,table_name,column_name,data_type,is_nullable,column_default
            FROM information_schema.columns WHERE table_schema IN ('instagram_sim','dealsense_core')
            ORDER BY 1,2,ordinal_position
        """).mappings().all()
        owners = {(s,t): o for s,t,o in found}
        return [{**col, "owner": owners.get((col["table_schema"], col["table_name"]))}
                for col in cols if (col["table_schema"], col["table_name"]) in owners]


def invariant_checks(engine, records):
    cases = {}
    with engine.connect() as conn, conn.begin() as tx:
        try:
            roles = assert_target(conn)
            sql(conn, f"SET LOCAL ROLE {quote(conn, roles['migration'])}")
            canonical = next(r for r in records["username_claims"] if r["canonical"])
            alias = next(r for r in records["username_claims"] if not r["canonical"])
            owner = canonical["creator_id"]
            other = next(r["id"] for r in records["creator_profiles"] if r["id"] not in (owner, alias["creator_id"]))
            unknown = next(r for r in records["content"] if r["timestamp_status"]=="legacy_timezone_unknown")
            comment = records["comments"][0]
            probes = (
                ("duplicate_canonical", "INSERT INTO instagram_sim.username_claims VALUES (%s,%s,true,'test')", ("x_second",owner), {"23505"}),
                ("case_equivalent", "INSERT INTO instagram_sim.username_claims VALUES (%s,%s,false,'test')", (canonical["username_key"].upper(),other), {"23514"}),
                ("historical_conflict", "INSERT INTO instagram_sim.username_claims VALUES (%s,%s,false,'test')", (alias["username_key"],other), {"23505"}),
                ("invalid_normalized", "INSERT INTO instagram_sim.username_claims VALUES ('abc!x',%s,false,'test')", (other,), {"23514"}),
                ("orphan_claim", "INSERT INTO instagram_sim.username_claims VALUES ('not_owned',999999,false,'test')", None, {"23503"}),
                ("owner_reassignment", "UPDATE instagram_sim.username_claims SET creator_id=%s WHERE username_key=%s", (other,alias["username_key"]), {"23514"}),
                ("claim_removal", "DELETE FROM instagram_sim.username_claims WHERE username_key=%s", (alias["username_key"],), {"23514"}),
                ("truncate_registry", "TRUNCATE instagram_sim.username_claims", None, {"23514"}),
                ("invalid_canonical_transition", "UPDATE instagram_sim.username_claims SET canonical=false WHERE username_key=%s", (canonical["username_key"],), {"23514"}),
                ("invalid_spotlight", "UPDATE instagram_sim.creator_profiles SET spotlight_order=1 WHERE id=%s", (unknown["creator_id"],), {"23514"}),
                ("native_boolean", "UPDATE instagram_sim.creator_profiles SET is_active=5 WHERE id=%s", (owner,), {"42804"}),
                ("unresolved_reactivation", "UPDATE instagram_sim.creator_profiles SET is_active=true WHERE id=%s", (unknown["creator_id"],), {"23514"}),
                ("fabricated_instant", "UPDATE instagram_sim.content SET published_at=now() WHERE id=%s", (unknown["id"],), {"23514"}),
                ("resolution_without_evidence", "UPDATE instagram_sim.content SET published_at=now(),timestamp_status='verified' WHERE id=%s", (unknown["id"],), {"23514"}),
                ("new_content_without_instant", """INSERT INTO instagram_sim.content(creator_id,slug,kind)
                    VALUES (%s,'missing-time','photo')""", (owner,), {"23514"}),
                ("new_unresolved_archived", """INSERT INTO instagram_sim.content(creator_id,slug,kind,source_published_at,timestamp_status)
                    VALUES (%s,'fake-archive','photo','2024-01-01 00:00:00','legacy_timezone_unknown')""", (unknown["creator_id"],), {"23514"}),
                ("non_legacy_comment", "UPDATE instagram_sim.comments SET attribution='native_persistent' WHERE id=%s", (comment["id"],), {"23514"}),
                ("cross_comment_revision", "UPDATE instagram_sim.comments SET current_revision=2 WHERE id=%s", (comment["id"],), {"23503"}),
                ("null_legacy_marker", "UPDATE dealsense_core.migration_imports SET legacy_revision=NULL", None, {"23502"}),
                ("new_content_naive_source", """INSERT INTO instagram_sim.content
                    (creator_id,slug,kind,published_at,source_published_at,timestamp_resolution_basis)
                    VALUES (%s,'naive-test','photo','2026-01-01T00:00:00Z','2026-01-01T00:00:00','test')""", (owner,), {"23514"}),
                ("orphan_content", """INSERT INTO instagram_sim.content
                    (creator_id,slug,kind,published_at,source_published_at,timestamp_resolution_basis)
                    VALUES (888888,'orphan-test','photo','2026-01-01T00:00:00Z','2026-01-01T00:00:00Z','test')""", None, {"23503"}),
            )
            for label, statement, args, states in probes:
                must_reject(conn, statement, states, args)
                cases[label] = "rejected"
            second = next(r for r in records["comments"] if r["id"] != comment["id"])
            sql(conn, "INSERT INTO instagram_sim.comment_revisions(comment_id,revision,body) VALUES (%s,2,'other-comment')", (second["id"],))
            must_reject(conn, "UPDATE instagram_sim.comments SET current_revision=2 WHERE id=%s", {"23503"}, (comment["id"],))
            cases["other_comment_has_revision_2"] = "rejected"
            sql(conn, """INSERT INTO instagram_sim.content
                (creator_id,slug,kind,published_at,source_published_at,timestamp_resolution_basis)
                VALUES (%s,'aware-test','photo','2026-01-01T00:00:00Z','2026-01-01T05:30:00+05:30','exact offset')""", (owner,))
            cases["new_content_with_explicit_offset"] = "accepted in rollback-only probe"
            # The permitted path requires an instant and a nonblank evidence reference.
            sql(conn, """UPDATE instagram_sim.content SET published_at='2026-11-01T10:00:00+00:00',
                timestamp_status='verified',timestamp_resolution_basis='Test fixture evidence' WHERE id=%s""", (unknown["id"],))
            assert sql(conn, "SELECT source_published_at FROM instagram_sim.content WHERE id=%s", (unknown["id"],)).scalar_one() == unknown["source_published_at"]
            assert sql(conn, "SELECT count(*) FROM instagram_sim.public_foundation_content WHERE id=%s", (unknown["id"],)).scalar_one() == 0
            cases["resolution_flow_original_and_archive_visibility"] = "passed in rollback-only probe"
            raise RevertProbe()
        except RevertProbe:
            tx.rollback()
    return cases


def concurrent_claim(engine):
    started = Event()
    proposed = Event()
    key = "ds02f3_race_one_owner"
    with engine.connect() as first, first.begin():
        owner1, owner2 = [r[0] for r in sql(first, "SELECT id FROM instagram_sim.creator_profiles ORDER BY id LIMIT 2")]
        sql(first, "INSERT INTO instagram_sim.username_claims VALUES (%s,%s,false,'race-test')", (key,owner1))

        def contender():
            try:
                with engine.begin() as second:
                    sql(second, "SET LOCAL statement_timeout='8s'")
                    started.set()
                    sql(second, "INSERT INTO instagram_sim.username_claims VALUES (%s,%s,false,'race-test')", (key,owner2))
            except DBAPIError as failure:
                proposed.set()
                return failure.orig.pgcode
            proposed.set()
            return "accepted"

        with ThreadPoolExecutor(max_workers=1) as workers:
            future = workers.submit(contender)
            assert started.wait(4)
            # The conflicting INSERT must wait for the transaction owning the claim.
            assert not proposed.wait(0.2)
            first.commit()
            assert future.result(timeout=10) == "23505"
    with engine.connect() as conn:
        assert sql(conn, "SELECT creator_id FROM instagram_sim.username_claims WHERE username_key=%s", (key,)).scalar_one() == owner1
    return {"loser_sqlstate": "23505", "first_owner_preserved": True}
