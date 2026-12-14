"""Install the version-two SQLite creator registry guards on the development pair."""

import argparse
from contextlib import closing
from datetime import datetime, timezone
import json
from pathlib import Path

from backend.scripts.migrate_creator_identity import (
    ROOT, _quick_check, development_pair, open_pair, pair_hashes, verify_completed_identity,
)
from backend.scripts.migrate_creator_roster import backup_pair, inspect_integrity, require_rollback_journals
from backend.services.username_registry import HARDENING_TRIGGERS, verify_hardened_creator_registry

VERSION = "DS-02B.2-R"


def _preserved_state(db):
    verify_completed_identity(db, require_registry_hardening=False)
    return (
        inspect_integrity(db, identity=True),
        db.execute("SELECT * FROM sim_usernames ORDER BY username_key").fetchall(),
        db.execute("SELECT * FROM sim_identity_migrations ORDER BY version").fetchall(),
    )


def upgrade_registry(sim_path, core_path, *, expected_state=None):
    """Install guards transactionally without replaying public identity changes."""
    with closing(open_pair(sim_path, core_path, "rw")) as db:
        require_rollback_journals(db)
        db.execute("BEGIN EXCLUSIVE")
        try:
            _quick_check(db)
            before = _preserved_state(db)
            if expected_state is not None and before != expected_state:
                raise ValueError("Development data changed after the backup")
            schema_before = db.execute("PRAGMA main.schema_version").fetchone()[0]
            for statement in HARDENING_TRIGGERS:
                db.execute(statement)
            verify_hardened_creator_registry(db)
            after = _preserved_state(db)
            if after != before:
                raise ValueError("Creator records, ownership or protected data changed")
            creator_count = db.execute("SELECT count(*) FROM sim_creators").fetchone()[0]
            registry_count = len(after[1])
            canonical_count = sum(row[2] for row in after[1])
            if canonical_count != creator_count:
                raise ValueError("Every completed identity must have one canonical claim")
            schema_after = db.execute("PRAGMA main.schema_version").fetchone()[0]
            result = {
                "version": VERSION,
                "schema_changed": schema_before != schema_after,
                "table_rows_written": db.total_changes,
                "protected_fingerprints": after[0],
                "creator_count": creator_count,
                "registry_count": registry_count,
                "canonical_count": canonical_count,
            }
            db.commit()
            return result
        except BaseException:
            db.rollback()
            raise


def activate_hardening(sim_path, core_path, backup, *, expected_hashes=None):
    paths = (sim_path, core_path)
    for path in paths:
        if any(Path(str(path) + suffix).exists() for suffix in ("-journal", "-wal", "-shm")):
            raise ValueError(f"Stop verified development writers before backing up {path.name}")
    before_hashes = pair_hashes(*paths)
    if expected_hashes is not None and before_hashes != expected_hashes:
        raise ValueError("Development database hashes changed after preflight")
    with closing(open_pair(*paths, "ro")) as db:
        db.execute("PRAGMA query_only=ON")
        _quick_check(db)
        expected_state = _preserved_state(db)
    backup_pair(*paths, backup)
    copies = tuple(backup / path.name for path in paths)
    with closing(open_pair(*copies, "ro")) as db:
        db.execute("PRAGMA query_only=ON")
        _quick_check(db)
        if _preserved_state(db) != expected_state:
            raise ValueError("Verified backup does not match the development state")
    if pair_hashes(*paths) != before_hashes:
        raise ValueError("Development databases changed during backup")
    result = upgrade_registry(*paths, expected_state=expected_state)
    after_hashes = pair_hashes(*paths)
    retry = upgrade_registry(*paths, expected_state=expected_state)
    if retry["schema_changed"] or retry["table_rows_written"] or pair_hashes(*paths) != after_hashes:
        raise RuntimeError("Registry hardening rerun changed the completed state")
    return {
        **result,
        "hashes_before": before_hashes,
        "hashes_after": after_hashes,
        "backup_path": str(backup),
        "backup_hashes": pair_hashes(*copies),
        "backup_verified": True,
        "rerun_wrote_zero_bytes": True,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", required=True)
    parser.add_argument("--expected-hashes", type=Path)
    args = parser.parse_args()
    expected = None if args.expected_hashes is None else json.loads(
        args.expected_hashes.read_text(encoding="utf-8")
    )["database_hashes"]
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f")
    backup = ROOT / ".local/backups" / f"ds02b2r-{stamp}"
    print(json.dumps(activate_hardening(*development_pair(), backup, expected_hashes=expected), indent=2))


if __name__ == "__main__":
    main()
