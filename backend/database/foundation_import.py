"""Read-only SQLite ingestion into a guarded, explicitly isolated PostgreSQL target."""
from contextlib import closing
from datetime import datetime, timezone
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
from uuid import NAMESPACE_URL, uuid5

from sqlalchemy import MetaData, Table, select

from backend.database.postgres_foundation import (
    REVISION, ROOT, assert_target, current_revision, quote,
)

SOURCE_DIR = ROOT / ".local/dealsense-data"
APPROVED_HASHES = (
    "41809540be9e615893226464183c417ffa3ae5e8415598ab6a0adbd0b10a657c",
    "e4ddce545d5c8652fdd2a9de1591bc1e37659ed1f32ae1bea9b77d4f8e00bf38",
)
APPROVED_MARKER = ("DS-02B.1C", "b808a8e4190a4d9aa8850fc2195d86163e10506a823bb28a2766072764515e7c")
IMPORT_VERSION = "ds02f3b-r-1"
UTC_EVIDENCE = "SQLite UTC writer: SimContent.posted_at default datetime.utcnow"
ARCHIVE_EVIDENCE = "seed_fashion_creators.py fixed naive base_anchor; same expression at 3a6508b and 32e182f"
SIM = "instagram_sim"
CORE = "dealsense_core"
OPERATIONS = {
    "creator_profiles": "sim_creators", "username_claims": "sim_usernames",
    "content": "sim_content", "comments": "sim_comments",
    "comment_revisions": "sim_comments", "activity_events": "sim_activity_logs",
    "enterprises": "enterprises", "promotions": "deals_promotions",
    "creator_promotion_listings": "creator_promotion_listings",
}
OFFLINE_ONLY = {"audience_comment_signals", "demand_snapshots", "instagram", "instagram_user", "post_comment"}


def digest(path):
    with path.open("rb") as stream:
        return sha256(stream.read()).hexdigest()


def source_hash(path):
    if any(Path(str(path) + ext).exists() for ext in ("-wal", "-shm", "-journal")):
        raise ValueError("SQLite sidecars require a separately reviewed consistent snapshot.")
    return digest(path)


def read_sqlite(path, expected):
    if source_hash(path) != expected:
        raise ValueError("SQLite fingerprint differs from its approved snapshot.")
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)) as conn:
        conn.execute("PRAGMA query_only=ON")
        conn.row_factory = sqlite3.Row
        if conn.execute("PRAGMA integrity_check").fetchone()[0] != "ok" or conn.execute(
            "PRAGMA foreign_key_check"
        ).fetchone():
            raise ValueError("SQLite source integrity failed.")
        names = [r[0] for r in conn.execute(
            "SELECT name FROM sqlite_schema WHERE type='table' AND name NOT LIKE 'sqlite_%'"
        )]
        # Retired data never has its contents read, including dormant credential columns.
        allowed = set(OPERATIONS.values()) | {"sim_identity_migrations"}
        rows = {n: [dict(r) for r in conn.execute('SELECT * FROM "'+n+'"')]
                for n in names if n in allowed}
        offline = {n: conn.execute('SELECT count(*) FROM "'+n+'"').fetchone()[0]
                   for n in names if n in OFFLINE_ONLY}
        if set(names) != set(rows) | set(offline):
            raise ValueError("Unexpected SQLite table requires a preservation decision.")
    if source_hash(path) != expected:
        raise ValueError("SQLite source changed during inspection.")
    return rows, offline


def utc(value, *, confirmed_naive_utc):
    if value is None:
        return None
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is None:
        if not confirmed_naive_utc:
            raise ValueError("Naive timestamp lacks confirmed timezone semantics.")
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def boolean(value):
    if value is None:
        return None
    if type(value) is not int or value not in (0, 1):
        raise ValueError("Expected a legacy SQLite Boolean encoded as integer 0 or 1.")
    return bool(value)


def numeric(value):
    return None if value is None else Decimal(str(value))


def preserve_rows(sim, core):
    def converted(row, *, times=(), bools=(), numbers=()):
        return {
            key: (utc(value, confirmed_naive_utc=True) if key in times else
                  boolean(value) if key in bools else numeric(value) if key in numbers else value)
            for key, value in row.items()
        }

    creators = [converted(r, times=("created_at",), bools=("is_active", "is_demo_creator"),
                          numbers=("engagement_rate",)) for r in sim["sim_creators"]]
    creator_by_id = {r["id"]: r for r in creators}
    if any(type(r["id"]) is not int or r["id"] <= 0 for r in creators):
        raise ValueError("Imported creator IDs must be positive integers.")
    claims = [converted(r, bools=("canonical",)) for r in sim["sim_usernames"]]
    contents = []
    renamed = {"content_slug": "slug", "media_type": "kind", "views": "imported_views",
               "likes": "imported_likes", "comments_count": "imported_comment_count"}
    for row in sim["sim_content"]:
        r = dict(row)
        raw = r.pop("posted_at")
        if raw is None:
            raise ValueError("A content record contains no source timestamp.")
        source_dt = datetime.fromisoformat(raw)
        unresolved = not creator_by_id[r["creator_id"]]["is_active"] and source_dt.tzinfo is None
        published = None if unresolved else utc(raw, confirmed_naive_utc=True)
        basis = None if unresolved else (
            UTC_EVIDENCE if source_dt.tzinfo is None else "Explicit offset in SQLite source"
        )
        contents.append({
            **{key: value for key, value in r.items() if key not in renamed},
            **{new: r[old] for old, new in renamed.items()},
            "published_at": published, "source_published_at": raw,
            "timestamp_status": "legacy_timezone_unknown" if unresolved else "verified",
            "timestamp_resolution_basis": basis,
        })
    comments = []
    revisions = []
    for r in sim["sim_comments"]:
        occurred = utc(r["created_at"], confirmed_naive_utc=True)
        comments.append({"id": r["id"], "content_id": r["content_id"], "created_at": occurred,
                         "original_handle": r["author_handle"], "attribution": "legacy_unverified",
                         "current_revision": 1})
        revisions.append({"comment_id": r["id"], "revision": 1, "body": r["text"],
                          "legacy_seed_label": r["intent_label"], "edited_at": occurred, "deletion": False})
    activity = [{"id": r["id"], "creator_id": r["creator_id"], "kind": r["event_type"],
                 "description": r["description"], "origin": "legacy",
                 "occurred_at": utc(r["created_at"], confirmed_naive_utc=True)}
                for r in sim["sim_activity_logs"]]
    listings = []
    for r in core["creator_promotion_listings"]:
        current = creator_by_id[r["sim_creator_id"]]
        # Stable IDs are authoritative. Refresh denormalized identity fields only.
        listings.append(converted({
            **r, "creator_handle": current["handle"], "creator_name": current["display_name"]
        }, times=("updated_at",), bools=("available_for_promo",), numbers=(
            "engagement_rate", "audience_demand_score", "promotion_fit_score", "recommended_fee"
        )))
    return {
        "creator_profiles": creators, "username_claims": claims, "content": contents,
        "comments": comments, "comment_revisions": revisions, "activity_events": activity,
        "enterprises": [converted(r, times=("created_at",), numbers=("monthly_budget",)) for r in core["enterprises"]],
        "promotions": [converted(r, times=("created_at",), numbers=("flat_fee", "commission_pct", "min_demand_score"))
                       for r in core["deals_promotions"]],
        "creator_promotion_listings": listings,
    }


def load_sources(core_path=None, *, fixture_hash=None):
    sim_path = SOURCE_DIR / "dealsense_sim.dev.db"
    if (core_path is None) != (fixture_hash is None):
        raise ValueError("Fixture path and fingerprint must be supplied together.")
    core_path = core_path or SOURCE_DIR / "dealsense_core.dev.db"
    if fixture_hash is not None and core_path.resolve() == (SOURCE_DIR / "dealsense_core.dev.db").resolve():
        raise ValueError("The production-like source cannot be used as a mutable fixture.")
    hashes = {"simulation": APPROVED_HASHES[0], "core": fixture_hash or APPROVED_HASHES[1]}
    sim, _ = read_sqlite(sim_path, hashes["simulation"])
    core, offline = read_sqlite(core_path, hashes["core"])
    marker = sim["sim_identity_migrations"]
    if len(marker) != 1 or (marker[0]["version"], marker[0]["manifest_sha256"]) != APPROVED_MARKER:
        raise ValueError("SQLite identity marker differs from the approved revision.")
    records = preserve_rows(sim, core)
    return records, hashes, offline, (sim_path, core_path)


def table(connection, name):
    return Table(name, MetaData(), schema=SIM if name in (
        "creator_profiles", "username_claims", "content", "comments", "comment_revisions", "activity_events"
    ) else CORE, autoload_with=connection, resolve_fks=False)


def canonical(value):
    if isinstance(value, datetime):
        return value.astimezone(timezone.utc).isoformat(timespec="microseconds")
    if isinstance(value, Decimal):
        return str(value.normalize())
    return value


def reconcile(connection, records):
    verification = {}
    for name, rows in records.items():
        t = table(connection, name)
        if not rows:
            if connection.execute(select(t).limit(1)).first():
                raise ValueError(f"Unexpected populated table: {name}")
            verification[name] = {"count": 0, "field_sha256": sha256(b"[]").hexdigest()}
            continue
        keys = tuple(rows[0])
        sort_keys = tuple(col.key for col in t.primary_key)
        expected = sorted(rows, key=lambda row: tuple(row[k] for k in sort_keys))
        actual = list(connection.execute(
            select(*(t.c[n] for n in keys)).order_by(*(t.c[n] for n in sort_keys))
        ).mappings())
        clean = lambda source: [
            {key: canonical(row[key]) for key in keys} for row in source
        ]
        if len(actual) != len(expected) or clean(actual) != clean(expected):
            raise ValueError(f"Field-level reconciliation failed: {name}")
        data = json.dumps(clean(actual), ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        verification[name] = {"count": len(actual), "field_sha256": sha256(data.encode()).hexdigest()}
    return verification


def reconcile_sequences(connection, saved):
    out = {}
    for owner_name in saved:
        t = table(connection, owner_name)
        if "id" not in t.c or t.c.id.identity is None:
            continue
        key = f"{t.schema}.{t.name}"
        seq = connection.exec_driver_sql(
            "SELECT pg_get_serial_sequence(%s,'id')", (key,)
        ).scalar_one()
        owner = connection.exec_driver_sql("""
            SELECT ns.nspname, sq.relname
            FROM pg_class sq JOIN pg_namespace ns ON ns.oid=sq.relnamespace
            JOIN pg_depend d ON d.objid=sq.oid AND d.deptype='i'
            JOIN pg_attribute a ON a.attrelid=d.refobjid AND a.attnum=d.refobjsubid
            WHERE sq.oid=%s::regclass AND d.refobjid=%s::regclass AND a.attname='id'
        """, (seq, key)).one()
        qualified = ".".join(quote(connection, n) for n in owner)
        floor = max((r["id"] for r in saved[owner_name]), default=0)
        next_value = floor + 1
        if floor < 0 or next_value >= 2**63:
            raise ValueError("Unsupported owned identity bound.")
        # ALTER SEQUENCE RESTART is transactional, unlike setval().
        connection.exec_driver_sql(f"ALTER SEQUENCE {qualified} RESTART WITH {next_value}")
        value, called = connection.exec_driver_sql(
            f"SELECT last_value,is_called FROM {qualified}"
        ).one()
        if value != next_value or called:
            raise RuntimeError("Sequence reconciliation mismatch.")
        out[owner_name] = {"owned_sequence": qualified, "next_id": next_value, "is_called": called}
    return out


def import_sources(connection, sources, *, fail_at=None):
    if not connection.in_transaction():
        raise RuntimeError("Import requires an explicit outer transaction.")
    roles = assert_target(connection)
    if current_revision(connection) != REVISION:
        raise RuntimeError("Target revision does not match the importer.")
    records, hashes, offline, paths = sources
    current_hashes = lambda: dict(zip(hashes, (source_hash(path) for path in paths)))
    if current_hashes() != hashes:
        raise ValueError("SQLite sources changed before import.")
    connection.exec_driver_sql(f"SET LOCAL ROLE {quote(connection, roles['migration'])}")
    connection.exec_driver_sql("SET LOCAL TIME ZONE 'UTC'")
    connection.exec_driver_sql("SELECT pg_advisory_xact_lock(824514603)")
    ledger = table(connection, "migration_imports")
    batch = uuid5(NAMESPACE_URL, IMPORT_VERSION + ":" + ":".join(hashes.values()))
    old = connection.execute(select(ledger)).mappings().all()
    if old:
        if len(old) != 1 or old[0]["id"] != batch or old[0]["source_sha256"] != hashes or old[0]["report"].get("phase") != "complete":
            raise ValueError("A different or incomplete import already owns this target.")
        checked = reconcile(connection, records)
        if checked != old[0]["report"]["verification"]:
            raise ValueError("Saved reconciliation does not match the current target.")
        connection.exec_driver_sql("RESET ROLE")
        return {"repeat": True, **old[0]["report"]}
    for name in records:
        t = table(connection, name)
        if connection.execute(select(t).limit(1)).first():
            raise ValueError("Import target contains records without the matching provenance marker.")
    unresolved = {
        str(r["id"]): {"creator_id": r["creator_id"], "original": r["source_published_at"]}
        for r in records["content"] if r["timestamp_status"] == "legacy_timezone_unknown"
    }
    detail = {"phase": "loading", "version": IMPORT_VERSION, "unresolved_content": unresolved,
              "offline_only_counts": offline}
    connection.execute(ledger.insert().values(id=batch, batch_key=str(batch), source_sha256=hashes,
        identity_manifest_sha256=APPROVED_MARKER[1], legacy_revision=APPROVED_MARKER[0], report=detail))
    for name, rows in records.items():
        if rows:
            connection.execute(table(connection, name).insert(), rows)
        if fail_at == name:
            raise RuntimeError("Injected import failure: " + name)
    connection.exec_driver_sql("SET CONSTRAINTS ALL IMMEDIATE")
    detail["verification"] = reconcile(connection, records)
    detail["sequences"] = reconcile_sequences(connection, records)
    if fail_at == "final":
        raise RuntimeError("Injected import failure: final")
    if current_hashes() != hashes:
        raise ValueError("SQLite sources changed during import.")
    detail["phase"] = "complete"
    connection.execute(ledger.update().where(ledger.c.id == batch).values(report=detail))
    connection.exec_driver_sql("RESET ROLE")
    return {"repeat": False, **detail}
