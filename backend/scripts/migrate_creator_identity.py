"""Apply the approved DS-02B.1C public identities to the isolated SQLite pair."""

import argparse
from contextlib import closing
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sqlite3

from backend.database.creator_identity import (
    VERSION, approved_identities, manifest_sha256, text_sha256,
)
from backend.database.creator_roster import reviewed_roster
from backend.database.sim_db import configure_sqlite_connection
from backend.services.username_registry import (
    TRIGGERS, normalize_username, username_schema_statements, verify_hardened_creator_registry,
)
from backend.scripts.migrate_creator_roster import backup_pair, inspect_integrity, require_rollback_journals

ROOT = Path(__file__).resolve().parents[2]
MARKER_DDL = """CREATE TABLE IF NOT EXISTS sim_identity_migrations (
    version TEXT PRIMARY KEY NOT NULL,
    manifest_sha256 TEXT NOT NULL
)"""


def pair_hashes(*files):
    return {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in files}


def open_pair(sim_path, core_path, mode):
    if sim_path.resolve() == core_path.resolve():
        raise ValueError("Expected separate simulation and core databases")
    db = sqlite3.connect(sim_path.resolve().as_uri() + "?mode=" + mode, uri=True, timeout=5)
    try:
        configure_sqlite_connection(db)
        db.execute("ATTACH DATABASE ? AS core", (core_path.resolve().as_uri() + "?mode=" + mode,))
        return db
    except BaseException:
        db.close()
        raise


def table_exists(db, name, *, schema="main"):
    return db.execute(f"SELECT 1 FROM {schema}.sqlite_master WHERE type='table' AND name=?", (name,)).fetchone() is not None


def migration_marker(db):
    return db.execute(
        "SELECT manifest_sha256 FROM sim_identity_migrations WHERE version=?", (VERSION,)
    ).fetchone() if table_exists(db, "sim_identity_migrations") else None


def _expected_claims():
    identities = approved_identities()
    return {claim[0]: claim[1:] for row in reviewed_roster()
            for claim in identities[row.creator_id].claims(row)}


def _check_external_namespace(db, keys):
    path = ROOT / "dealsense/ai_engine/datasets/processed/unified_influencers.json"
    records = json.loads(path.read_text(encoding="utf-8"))
    research = {normalize_username(r.get("instagram_handle") or r.get("handle")) for r in records}
    authors = {normalize_username(h) for (h,) in db.execute("SELECT DISTINCT author_handle FROM sim_comments")}
    accounts = set()
    if table_exists(db, "instagram_user", schema="core"):
        accounts = {normalize_username(h) for (h,) in db.execute("SELECT username FROM core.instagram_user")}
    conflicts = (research | accounts | authors) & keys
    if conflicts:
        raise ValueError(f"Username conflicts with existing research, account or audience handle: {sorted(conflicts)}")


def registered_identities(db, approved):
    """Additional IDs require a distinct, authenticated and permanent origin."""
    if not table_exists(db, "demo_creator_registrations"):
        return {}
    records = db.execute("""SELECT r.creator_id,r.username,c.handle,c.data_source,c.previous_handle,
            c.spotlight_order,c.is_demo_creator,s.username,s.role,a.username,a.role,p.account_id=r.social_account_id
        FROM demo_creator_registrations r
        LEFT JOIN sim_creators c ON c.id=r.creator_id
        LEFT JOIN social_accounts s ON s.id=r.social_account_id
        LEFT JOIN core_accounts a ON a.id=r.core_account_id
        LEFT JOIN creator_account_profiles p ON p.creator_id=r.creator_id""")
    result = {}
    for cid, key, *fields in records:
        if (cid in approved or normalize_username(key) != key or
                fields != ["@" + key, "local_demo_registration", None, None, 1,
                           key, "creator", key, "creator", 1]):
            raise ValueError("Invalid local creator provenance")
        result[cid] = key
    if db.execute("""SELECT 1 FROM demo_creator_registrations r JOIN creator_links l USING(creator_id)
        WHERE l.core_account_id<>r.core_account_id OR l.social_account_id<>r.social_account_id""").fetchone():
        raise ValueError("Conflicting local creator link")
    return result


def _validate(db):
    """Classify complete source/target states and reject mixed or ambiguous provenance."""
    approved = approved_identities()
    old = {r.creator_id: r for r in reviewed_roster()}
    rows = db.execute("""SELECT id,display_name,handle,bio,niche,is_active,
                        is_demo_creator,spotlight_order,previous_handle,data_source FROM sim_creators""").fetchall()
    registered = registered_identities(db, approved)
    if {r[0] for r in rows} != set(approved) | set(registered):
        raise ValueError("The complete DS-02B roster of 120 stable IDs is required")
    modes = set()
    current = {}
    for cid, name, handle, bio, *protected in rows:
        if cid in registered:
            current[cid] = registered[cid]
            continue
        target = approved[cid]
        past = old[cid]
        if tuple(protected) != (past.niche, past.is_active, past.is_demo, past.spotlight_order,
                                past.previous_handle, "simulated_instagram"):
            raise ValueError(f"Unexpected protected identity provenance for creator {cid}")
        if (name, handle, bio) == (target.display_name, target.handle, target.bio):
            modes.add("approved")
        elif (name, handle, text_sha256(bio)) == (past.full_name, past.new_username, target.previous_bio_sha256):
            modes.add("legacy")
        else:
            raise ValueError(f"Unexpected public identity provenance for creator {cid}")
        current[cid] = normalize_username(handle)
    if len(modes) != 1:
        raise ValueError("Mixed creator identity generations")
    state = modes.pop()
    marker = migration_marker(db)
    if marker is not None and (marker != (manifest_sha256(),) or state != "approved"):
        raise ValueError("Identity completion marker conflicts with roster provenance")
    existing = {}
    if table_exists(db, "sim_usernames"):
        existing = {k: (cid, bool(canonical), provenance) for k, cid, canonical, provenance
                    in db.execute("SELECT username_key,creator_id,canonical,provenance FROM sim_usernames")}
    expected = _expected_claims()
    for cid, key in registered.items():
        if key in expected or state != "approved" or not marker:
            raise ValueError("Registration conflicts with reviewed roster")
        expected[key] = (cid, True, "local_demo_registration")
    for key, claim in existing.items():
        cid, canonical, provenance = claim
        if normalize_username(key) != key or cid not in current or not provenance:
            raise ValueError(f"Invalid registered username {key}")
        if key in expected and claim != expected[key]:
            raise ValueError(f"Conflicting ownership or provenance for username {key}")
        if canonical and current[cid] != key:
            raise ValueError(f"Canonical username disagrees with creator {cid}")
    if state == "legacy" and any(canonical for _, canonical, _ in existing.values()):
        raise ValueError("Legacy roster already contains unexpected canonical registry claims")
    if state == "approved" and any(existing.get(key) != claim for key, claim in expected.items()):
        raise ValueError("Approved roster has an incomplete or conflicting username registry")
    _check_external_namespace(db, set(expected) | set(existing))
    return state, marker, expected, existing


def _stale_listings(db):
    return db.execute("""
        SELECT COUNT(*) FROM core.creator_promotion_listings l
        JOIN sim_creators c ON c.id=l.sim_creator_id
        WHERE l.creator_handle IS NOT c.handle OR l.creator_name IS NOT c.display_name
    """).fetchone()[0]


def verify_completed_identity(db, *, require_marker=True, require_registry_hardening=True):
    state, marker, expected, existing = _validate(db)
    if state != "approved" or (require_marker and (not marker or _stale_listings(db))):
        raise ValueError("DS-02B.1C state is incomplete or the core identity display is stale")
    if require_marker:
        actual_triggers = {name for (name,) in db.execute(
            "SELECT name FROM sqlite_master WHERE type='trigger' AND name LIKE 'sim_username_%'"
        )}
        expected_triggers = {statement.split()[5] for statement in TRIGGERS}
        if not expected_triggers <= actual_triggers:
            raise ValueError("Permanent username registry triggers are missing")
        if require_registry_hardening:
            verify_hardened_creator_registry(db)
    return len(existing), len(set(existing) - expected.keys())


def _quick_check(db):
    for schema in ("main", "core"):
        if db.execute(f"PRAGMA {schema}.quick_check").fetchall() != [("ok",)]:
            raise ValueError(f"SQLite integrity check failed in {schema}")


def migrate_identity(sim_path, core_path, *, expected_protected=None, after_reconcile=None):
    """Atomic identity and listing update. The optional callback is for rollback tests."""
    with closing(open_pair(sim_path, core_path, "rw")) as db:
        require_rollback_journals(db)
        db.execute("BEGIN EXCLUSIVE")
        try:
            _quick_check(db)
            before = inspect_integrity(db, identity=True)
            if expected_protected is not None and before != expected_protected:
                raise ValueError("Protected database state changed after preflight")
            state, marker, expected, existing = _validate(db)
            if not marker:
                for statement in username_schema_statements():
                    db.execute(statement)
                db.execute(MARKER_DDL)
                if state == "legacy":
                    db.executemany("UPDATE sim_creators SET display_name=?,handle=?,bio=? WHERE id=?",
                                   [(r.display_name, r.handle, r.bio, r.creator_id)
                                    for r in approved_identities().values()])
                    db.executemany("""INSERT INTO sim_usernames
                                   (username_key,creator_id,canonical,provenance) VALUES (?,?,?,?)""",
                                   [(key, *claim) for key, claim in expected.items() if key not in existing])
                db.execute("""
                    UPDATE core.creator_promotion_listings AS l
                    SET (creator_name, creator_handle) =
                        (SELECT display_name, handle FROM sim_creators WHERE id=l.sim_creator_id)
                    WHERE EXISTS (SELECT 1 FROM sim_creators c WHERE c.id=l.sim_creator_id
                        AND (l.creator_handle IS NOT c.handle OR l.creator_name IS NOT c.display_name))
                """)
                if after_reconcile:
                    after_reconcile()
                _validate(db)
                if _stale_listings(db):
                    raise ValueError("Core identity reconciliation is incomplete")
            after = inspect_integrity(db, identity=True)
            if before != after:
                raise ValueError("Protected data changed during identity migration")
            if not marker:
                db.execute("INSERT INTO sim_identity_migrations VALUES (?,?)", (VERSION, manifest_sha256()))
            registry_count, additional_alias_count = verify_completed_identity(db)
            result = {"version": VERSION, "before": before, "after": after, "already_applied": bool(marker),
                      "rows_written": db.total_changes, "registry_count": registry_count,
                      "additional_historical_aliases": additional_alias_count}
            db.commit()
            return result
        except BaseException:
            db.rollback()
            raise


def development_pair():
    data = ROOT / ".local/dealsense-data"
    if data.resolve() != data:
        raise ValueError("Development database directory must not redirect outside the worktree")
    paths = tuple(data / name for name in ("dealsense_sim.dev.db", "dealsense_core.dev.db"))
    for path in paths:
        if path.resolve() != path or not path.is_file() or path.stat().st_nlink != 1:
            raise ValueError(f"Expected a separate development database: {path}")
    return paths


def activate(sim_path, core_path, backup, expected_hashes=None):
    for path in (sim_path, core_path):
        if any(Path(str(path) + suffix).exists() for suffix in ("-journal", "-wal", "-shm")):
            raise ValueError(f"Stop verified development writers before backing up {path.name}")
    before = pair_hashes(sim_path, core_path)
    if expected_hashes is not None and before != expected_hashes:
        raise ValueError("Development database hashes changed after preflight")
    with closing(open_pair(sim_path, core_path, "ro")) as db:
        db.execute("PRAGMA query_only=ON")
        _quick_check(db)
        _validate(db)
        protected = inspect_integrity(db, identity=True)
    backup_pair(sim_path, core_path, backup)
    copies = (backup / sim_path.name, backup / core_path.name)
    with closing(open_pair(*copies, "ro")) as db:
        db.execute("PRAGMA query_only=ON")
        _quick_check(db)
        _validate(db)
        if inspect_integrity(db, identity=True) != protected:
            raise ValueError("The backup pair does not match the preflight data")
    if pair_hashes(sim_path, core_path) != before:
        raise ValueError("Development data changed during backup")
    try:
        result = migrate_identity(sim_path, core_path, expected_protected=protected)
    except BaseException:
        if pair_hashes(sim_path, core_path) != before:
            raise RuntimeError(f"Database changed after failure. Reconcile both files using {backup}")
        raise
    after = pair_hashes(sim_path, core_path)
    retry = migrate_identity(sim_path, core_path, expected_protected=protected)
    if not retry["already_applied"] or retry["rows_written"] or pair_hashes(sim_path, core_path) != after:
        raise RuntimeError(f"Identity rerun changed the completed state; verified backup at {backup}")
    return {**result, "hashes_before": before, "hashes_after": after, "backup_path": str(backup),
            "backup_hashes": pair_hashes(*copies), "backup_verified": True, "idempotent_hashes": True,
            "rerun_rows_written": retry["rows_written"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", required=True)
    parser.add_argument("--expected-hashes", type=Path, help="Optional preflight JSON containing database_before")
    args = parser.parse_args()
    expected = None if args.expected_hashes is None else json.loads(
        args.expected_hashes.read_text(encoding="utf-8"))["database_before"]
    backup = ROOT / ".local/backups" / ("ds02b1c-" + datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f"))
    print(json.dumps(activate(*development_pair(), backup, expected), indent=2))


if __name__ == "__main__":
    main()
