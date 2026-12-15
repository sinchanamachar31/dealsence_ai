"""Consistent pair backup and recovery to fresh destinations only."""
import hashlib
import json
import sqlite3
from contextlib import ExitStack, closing
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ACTIVE = ROOT / ".local/audience-development/integration"
BACKUPS = ROOT.parent / "dealsence-integration-backups"
FILES = ("sim.sqlite", "core.sqlite")


def require(value, message):
    if not value:
        raise RuntimeError(message)


def connect(path, mode="ro"):
    return sqlite3.connect(path.resolve().as_uri() + "?mode=" + mode, uri=True, timeout=15)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def inventory(db, alias="main"):
    require(db.execute(f"PRAGMA {alias}.integrity_check").fetchall() == [("ok",)], "Integrity failure")
    require(not db.execute(f"PRAGMA {alias}.foreign_key_check").fetchall(), "Foreign key failure")
    objects = db.execute(f"SELECT type,name,sql FROM {alias}.sqlite_schema ORDER BY type,name").fetchall()
    result = {}
    for kind, name, sql in objects:
        h = hashlib.sha256(str(sql).encode())
        if kind == "table":
            quoted = name.replace('"', '""')
            for row in db.execute(f'SELECT * FROM {alias}."{quoted}" ORDER BY rowid'):
                h.update(repr(row).encode())
        result[kind + ":" + name] = h.hexdigest()
    return result


def recover(folder, target):
    manifest = json.loads((folder / "manifest.json").read_text())
    target.mkdir(parents=True, exist_ok=False)
    for name in FILES:
        src = folder / name
        require(digest(src) == manifest[name]["sha256"], "Snapshot checksum mismatch")
        with closing(connect(src)) as source, closing(sqlite3.connect(target / name)) as dest:
            source.backup(dest)
            require(inventory(dest) == manifest[name]["inventory"], "Recovery mismatch")
    return target


def backup():
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    folder = BACKUPS / stamp
    folder.mkdir(parents=True, exist_ok=False)
    manifest = {}
    with ExitStack() as stack:
        # Reserve both writers, then capture committed pages (including WAL) with independent readers.
        for name in FILES:
            lock = stack.enter_context(closing(connect(ACTIVE / name, "rw")))
            lock.execute("BEGIN IMMEDIATE")
        for name in FILES:
            dest = folder / name
            with closing(connect(ACTIVE / name)) as src, closing(sqlite3.connect(dest)) as dst:
                src.backup(dst)
                data = inventory(src)
                require(data == inventory(dst), "Backup mismatch")
            manifest[name] = {"inventory": data, "sha256": digest(dest)}
    (folder / "manifest.json").write_text(json.dumps(manifest, indent=2))
    recover(folder, ROOT / ".local/phase1" / stamp / "recovered")
    print(folder)
    return folder


if __name__ == "__main__":
    backup()
