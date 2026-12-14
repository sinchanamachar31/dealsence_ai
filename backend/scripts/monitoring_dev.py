
"""Apply the explicit SQLite development migration or run the ingestion worker."""
import argparse
from pathlib import Path
import secrets
import time

from sqlalchemy import inspect
from sqlalchemy.exc import DBAPIError

from backend.core.config import PROJECT_ROOT
from backend.database.audience_runtime import AudienceRuntime, isolated_path, sqlite_engine
from backend.services.observation_worker import tick, sweep


def open_demo(name):
    # Resolve and validate the final path before opening any writable connection.
    path = isolated_path(PROJECT_ROOT / ".local" / "audience-development" / name / "sim.sqlite")
    if not path.is_file() or not path.with_name("core.sqlite").is_file():
        raise RuntimeError("Prepare a named isolated audience demo first.")
    runtime = AudienceRuntime(sqlite_engine(path), secrets.token_bytes(32), ["http://127.0.0.1:3300"], loopback_http=True)
    with runtime.transaction() as db:
        if not all(inspect(db).has_table(table.name) for table in runtime.schema.tables):
            runtime.engine.dispose()
            raise RuntimeError("Apply the previous isolated audience schema first.")
    return runtime


def upgrade(runtime):
    schema = runtime.monitoring
    with runtime.transaction(write=True) as db:
        schema.metadata.create_all(db, tables=schema.tables)
        if not schema.installed(db):
            raise RuntimeError("The explicit monitoring migration failed.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name", help="Existing isolated audience demo name")
    parser.add_argument("action", choices=("migrate", "once", "worker"))
    args = parser.parse_args()
    if (not args.name or args.name in (".", "..") or Path(args.name).name != args.name
        or any(character not in "abcdefghijklmnopqrstuvwxyz0123456789-_" for character in args.name)):
        parser.error("Use the simple name of a prepared isolated demo.")
    runtime = open_demo(args.name)
    schema = runtime.monitoring
    try:
        if args.action == "migrate":
            upgrade(runtime)
            print("Isolated monitoring migration complete.")
            return
        with runtime.transaction() as db:
            if not schema.installed(db):
                raise RuntimeError("Run the explicit monitoring migration before starting the worker.")
        if args.action == "once":
            tick(runtime, schema)
            sweep(runtime, schema)
            print("One ingestion cycle complete.")
            return
        print("Monitoring worker running. Press Ctrl+C to stop.", flush=True)
        next_cleanup = 0
        while True:
            try:
                tick(runtime, schema)
                if time.monotonic() >= next_cleanup:
                    sweep(runtime, schema)
                    next_cleanup = time.monotonic() + 30
            except DBAPIError:
                print("Temporary database failure. Durable work will be retried.", flush=True)
                time.sleep(2)
            time.sleep(1)
    except KeyboardInterrupt:
        return
    finally:
        runtime.engine.dispose()


if __name__ == "__main__":
    main()
