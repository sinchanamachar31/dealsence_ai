"""Apply the reviewed DS-02B roster to the isolated development SQLite pair."""

import argparse
import csv
import hashlib
import json
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from backend.database.creator_roster import HANDLE_PATTERN, ROSTER_COLUMNS, RosterEntry, reviewed_roster
from backend.database.sim_db import configure_sqlite_connection


def validate_roster(roster: tuple[RosterEntry, ...]) -> None:
    handles = {row.new_username.casefold() for row in roster}
    old_handles = {row.old_username.casefold() for row in roster}
    if len(handles) != len(roster) or len(old_handles) != len(roster):
        raise ValueError("The reviewed roster has a case-insensitive handle collision")
    if any(not HANDLE_PATTERN.fullmatch(row.new_username) for row in roster):
        raise ValueError("The reviewed roster contains an invalid Instagram-style handle")
    if any(row.previous_handle and row.new_username.casefold() in old_handles for row in roster):
        raise ValueError("A replacement handle collides with an existing handle or alias")
    demos = [row for row in roster if row.is_demo]
    if (
        len(roster) != 120 or len({row.creator_id for row in roster}) != 120
        or sum(row.is_active for row in roster) != 100
        or sum(bool(row.previous_handle) for row in roster) != 115
        or sorted(row.spotlight_order for row in demos if row.spotlight_order is not None) != [1, 2, 3, 4, 5]
        or len(demos) != 5
        or any(not row.is_active or row.previous_handle for row in demos)
        or any(not row.full_name.strip() for row in roster)
    ):
        raise ValueError("The manifest does not match the approved DS-02B roster")


def inspect_integrity(db: sqlite3.Connection, *, identity=False) -> dict:
    excluded = {"sim_creators": {"handle", *ROSTER_COLUMNS}, "core.creator_promotion_listings": {"creator_handle"}}
    tables = [
        "sim_creators", "sim_content", "sim_comments", "sim_activity_logs",
        "core.creator_promotion_listings", "core.audience_comment_signals",
        "core.enterprises", "core.deals_promotions", "core.demand_snapshots",
    ]
    if identity:
        excluded = {
            "sim_creators": {"handle", "display_name", "bio"},
            "core.creator_promotion_listings": {"creator_handle", "creator_name"},
        }
        tables = [
            name if schema == "main" else f"{schema}.{name}"
            for schema in ("main", "core")
            for (name,) in db.execute(
                f"SELECT name FROM {schema}.sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
            )
            if not (schema == "main" and name in {"sim_usernames", "sim_identity_migrations"})
        ]
    fingerprints = {}
    for table in tables:
        schema, _, name = table.rpartition(".")
        qualified = (schema or "main") + '."' + name.replace('"', '""') + '"'
        order = "rowid" if identity and not any(
            column[1] == "id" for column in db.execute(f'PRAGMA {schema or "main"}.table_info("{name.replace(chr(34), chr(34) * 2)}")')
        ) else "id"
        cursor = db.execute(f"SELECT * FROM {qualified} ORDER BY {order}")
        indices = [i for i, col in enumerate(cursor.description) if col[0] not in excluded.get(table, ())]
        digest = hashlib.sha256()
        count = 0
        for row in cursor:
            digest.update(json.dumps([row[i] for i in indices], ensure_ascii=False).encode("utf-8") + b"\n")
            count += 1
        fingerprints[table] = {"rows": count, "sha256": digest.hexdigest()}
    foreign_errors = sum(len(db.execute(f"PRAGMA {name}.foreign_key_check").fetchall()) for name in ("main", "core"))
    cross_errors = db.execute("""
        SELECT (SELECT count(*) FROM core.creator_promotion_listings l
                LEFT JOIN sim_creators c ON c.id=l.sim_creator_id WHERE c.id IS NULL)
             + (SELECT count(*) FROM core.audience_comment_signals s
                LEFT JOIN sim_creators c ON c.id=s.sim_creator_id
                LEFT JOIN sim_content p ON p.id=s.sim_post_id
                LEFT JOIN sim_comments m ON m.id=s.sim_comment_id
                WHERE c.id IS NULL OR p.creator_id IS NOT c.id
                  OR (s.sim_comment_id IS NOT NULL AND m.content_id IS NOT p.id))
    """).fetchone()[0]
    if foreign_errors or cross_errors:
        raise ValueError(f"Integrity check failed: {foreign_errors} foreign keys, {cross_errors} cross-database references")
    return fingerprints


def require_rollback_journals(db: sqlite3.Connection) -> None:
    for name in ("main", "core"):
        if db.execute(f"PRAGMA {name}.journal_mode").fetchone()[0] != "delete":
            raise ValueError("Both SQLite files must use DELETE journaling for a two-file recovery journal")
        if db.execute(f"PRAGMA {name}.synchronous").fetchone()[0] < 2:
            raise ValueError("Both SQLite files must use FULL or EXTRA synchronization")


def migrate_roster(sim_path: Path, core_path: Path, expected_baseline: dict | None = None) -> dict:
    roster = reviewed_roster()
    validate_roster(roster)
    with closing(sqlite3.connect(sim_path.resolve().as_uri() + "?mode=rw", uri=True, timeout=2)) as db:
        configure_sqlite_connection(db)
        db.execute("ATTACH DATABASE ? AS core", (core_path.resolve().as_uri() + "?mode=rw",))
        require_rollback_journals(db)
        db.execute("BEGIN EXCLUSIVE")
        try:
            before = inspect_integrity(db)
            if expected_baseline is not None and before != expected_baseline:
                raise ValueError("Development data changed after the backup")
            from backend.scripts.migrate_creator_identity import (
                migration_marker, table_exists, verify_completed_identity,
            )

            marker = migration_marker(db)
            seeded = table_exists(db, "sim_usernames") and db.execute(
                "SELECT 1 FROM sim_usernames WHERE canonical LIMIT 1"
            ).fetchone()
            if marker or seeded:
                registry_count, _ = verify_completed_identity(db, require_marker=bool(marker))
                db.commit()
                return {"before": before, "after": before, "already_applied": True, "rows_written": 0,
                        "handles_corrected": 0, "advanced_identity_version": "DS-02B.1C",
                        "registry_count": registry_count}
            actual = {
                cid: (name, handle, niche, bool(demo), source)
                for cid, name, handle, niche, demo, source in db.execute(
                    "SELECT id,display_name,handle,niche,is_demo_creator,data_source FROM sim_creators"
                )
            }
            if len(actual) != len(roster) or any(
                actual.get(row.creator_id) not in {
                    (row.full_name, handle, row.niche, row.is_demo, "simulated_instagram")
                    for handle in (row.old_username, row.new_username)
                }
                for row in roster
            ):
                raise ValueError("Database identities or provenance do not match the reviewed cohort")
            renamed = sum(
                row.previous_handle is not None and actual[row.creator_id][1] == row.new_username
                for row in roster
            )
            if renamed not in (0, 115):
                raise ValueError("Mixed old and corrected roster detected; verify the database before retrying")
            columns = {row[1] for row in db.execute("PRAGMA table_info(sim_creators)")}
            already_applied = renamed == 115
            if already_applied and not ROSTER_COLUMNS.keys() <= columns:
                raise ValueError("Corrected identities lack expected migration columns")
            if not already_applied:
                for name, definition in ROSTER_COLUMNS.items():
                    if name not in columns:
                        db.execute(f"ALTER TABLE sim_creators ADD COLUMN {name} {definition}")
                db.executemany(
                    "UPDATE sim_creators SET handle=?, is_active=?, spotlight_order=?, previous_handle=? WHERE id=?",
                    [(row.new_username, row.is_active, row.spotlight_order, row.previous_handle, row.creator_id)
                     for row in roster],
                )
                db.execute("""
                    UPDATE core.creator_promotion_listings AS listing
                    SET creator_handle = (SELECT handle FROM sim_creators WHERE id=listing.sim_creator_id)
                    WHERE creator_handle IS NOT
                        (SELECT handle FROM sim_creators WHERE id=listing.sim_creator_id)
                """)
            expected_state = [
                (row.creator_id, row.new_username, int(row.is_active), row.spotlight_order, row.previous_handle)
                for row in roster
            ]
            actual_state = db.execute(
                "SELECT id,handle,is_active,spotlight_order,previous_handle FROM sim_creators ORDER BY id"
            ).fetchall()
            if actual_state != expected_state:
                raise ValueError("The persisted roster does not match the reviewed migration")
            stale_listings = db.execute("""
                SELECT count(*) FROM core.creator_promotion_listings l
                JOIN sim_creators c ON c.id=l.sim_creator_id WHERE l.creator_handle IS NOT c.handle
            """).fetchone()[0]
            after = inspect_integrity(db)
            if before != after or stale_listings:
                raise ValueError("Migration did not preserve the protected rows and relationships")
            changes = db.total_changes
            db.commit()
        except Exception:
            db.rollback()
            raise
    return {
        "before": before, "after": after, "creators_total": 120, "active": 100, "inactive": 20,
        "demo": 5, "handles_corrected": 0 if already_applied else 115,
        "already_applied": already_applied, "rows_written": changes,
    }


def backup_pair(sim_path: Path, core_path: Path, folder: Path) -> dict:
    folder.mkdir(parents=True, exist_ok=False)
    for source in (sim_path, core_path):
        if any(Path(str(source) + suffix).exists() for suffix in ("-journal", "-wal", "-shm")):
            raise ValueError(f"Stop writers and check SQLite sidecars for {source.name}")
        with (
            closing(sqlite3.connect(source.resolve().as_uri() + "?mode=ro", uri=True)) as live,
            closing(sqlite3.connect(folder / source.name)) as copy,
        ):
            live.backup(copy)
            if copy.execute("PRAGMA quick_check").fetchone() != ("ok",):
                raise ValueError(f"Failed backup integrity check for {source.name}")
    with closing(sqlite3.connect(folder / sim_path.name)) as copy:
        copy.execute("ATTACH DATABASE ? AS core", (str(folder / core_path.name),))
        return inspect_integrity(copy)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", required=True)
    parser.parse_args()
    root = Path(__file__).resolve().parents[2]
    local = root / ".local"
    data = local / "dealsense-data"
    if data.resolve() != data:
        raise ValueError("The development database directory must not redirect outside the worktree")
    sim_path, core_path = (data / name for name in ("dealsense_sim.dev.db", "dealsense_core.dev.db"))
    for path in (sim_path, core_path):
        if path.resolve() != path or not path.is_file() or path.stat().st_nlink != 1:
            raise ValueError(f"Expected a separate development database: {path}")
    backup = local / "backups" / ("ds02b-" + datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f"))
    baseline = backup_pair(sim_path, core_path, backup)
    result = migrate_roster(sim_path, core_path, baseline)
    result["verified_backup"] = str(backup)
    if result.get("advanced_identity_version"):
        print(json.dumps(result, indent=2))
        return
    with closing(sqlite3.connect(sim_path.as_uri() + "?mode=ro", uri=True)) as db:
        cursor = db.execute("""
            SELECT id AS creator_id,display_name,handle,niche,is_active,is_demo_creator,spotlight_order
            FROM sim_creators ORDER BY id
        """)
        audit = local / "audits" / "DS-02B"
        audit.mkdir(parents=True, exist_ok=True)
        with (audit / "creator_population_after.csv").open("w", encoding="utf-8", newline="") as output:
            writer = csv.writer(output)
            writer.writerow(col[0] for col in cursor.description)
            writer.writerows(cursor)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
