
"""Create or reopen an isolated fictional audience demo without modifying the source."""
import argparse
from contextlib import closing
from getpass import getpass
from pathlib import Path
import random
import re
import secrets
import sqlite3
import sys
from uuid import NAMESPACE_URL, uuid5

from sqlalchemy import func, insert, select

from backend.core.config import PROJECT_ROOT
from backend.database.audience_runtime import AudienceRuntime, isolated_path, sqlite_engine
from backend.database.audience_schema import AudienceSchema, install_sqlite_username_guards
from backend.services import audience_auth as auth

SOURCE = PROJECT_ROOT / ".local" / "dealsense-data"
FIRST = ("aanya", "aarav", "aditi", "anaya", "arjun", "dev", "diya", "ishaan", "kabir", "meera",
         "neel", "nisha", "riya", "rohan", "sana", "tara", "veena", "vikram", "zara", "zoya")
LAST = ("das", "desai", "gill", "gupta", "iyer", "jain", "joshi", "kapoor", "khan", "menon",
        "nair", "patel", "rao", "reddy", "roy", "saxena", "sethi", "shah", "singh", "verma")
INTERESTS = ("budget tech", "skincare", "everyday fitness", "easy cooking", "zero-waste home",
             "study tools", "gardening", "nutrition", "home organization", "personal care")


def seed(runtime):
    tables = runtime.schema
    accounts = tables.accounts["social"]
    with runtime.transaction(write=True) as db:
        existing = set(db.scalars(select(tables.personas.c.account_id)))
        for index in range(1000):
            actor = str(uuid5(NAMESPACE_URL, f"dealsense/fictional-audience/v1/{index}"))
            if actor in existing:
                continue
            first = FIRST[index % len(FIRST)]
            last = LAST[index // len(FIRST) % len(LAST)]
            name = f"{first}.{last}{100 + index // (len(FIRST) * len(LAST))}"
            auth.add_account(db, runtime, "social", name, "audience", account_id=actor)
            random_source = random.Random(actor)
            db.execute(insert(tables.personas).values(account_id=actor, preferences={
                "interests": random_source.sample(INTERESTS, random_source.randint(2, 5)),
                "purchase_preferences": random_source.sample(("low cost", "durability", "local brands",
                    "easy returns", "reviews", "independently tested", "low waste"), 3),
                "budget_band": random_source.choice(("budget", "mid-range", "premium")),
                "activity": random_source.choice(("occasional", "regular", "frequent")),
                "engagement": random_source.sample(("read", "like", "save", "comment", "reply"), 2),
            }))
        return db.scalar(select(func.count()).select_from(tables.personas.join(
            accounts, accounts.c.id == tables.personas.c.account_id)))


def provision_creator(runtime, creator_id, password):
    tables = runtime.schema
    with runtime.transaction(write=True) as db:
        handle = db.scalar(select(tables.creators.c.handle).where(
            tables.creators.c.id == creator_id, tables.creators.c.is_active.is_(True)).with_for_update())
        if handle is None:
            raise ValueError("Only an active existing profile can be provisioned.")
        if db.scalar(select(tables.owners.c.account_id).where(tables.owners.c.creator_id == creator_id)):
            raise ValueError("That profile already has a provisioned account.")
        name = auth.username(handle)
        account = auth.add_account(db, runtime, "social", name, "creator", auth.credentials(password))
        db.execute(insert(tables.owners).values(creator_id=creator_id, account_id=account))
    return name


def copy_source(source, destination):
    if not source.is_file() or any(Path(str(source) + suffix).exists() for suffix in ("-wal", "-shm", "-journal")):
        raise ValueError("A stable, isolated development source without SQLite sidecars is required.")
    with closing(sqlite3.connect(source.as_uri() + "?mode=ro&immutable=1", uri=True)) as src:
        with closing(sqlite3.connect(destination)) as dst:
            src.backup(dst)


def prepare(name):
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,39}", name, re.ASCII):
        raise ValueError("Use a simple isolated demo name.")
    path = isolated_path(PROJECT_ROOT / ".local" / "audience-development" / name / "sim.sqlite")
    if not path.parent.exists():
        path.parent.mkdir(parents=True)
        copy_source(SOURCE / "dealsense_sim.dev.db", path)
        copy_source(SOURCE / "dealsense_core.dev.db", path.with_name("core.sqlite"))
    if not path.is_file() or not path.with_name("core.sqlite").is_file():
        raise ValueError("This name refers to an incomplete setup. Choose another isolated demo name.")
    engine = sqlite_engine(path)
    schema = AudienceSchema()
    with engine.begin() as connection:
        connection.exec_driver_sql("BEGIN IMMEDIATE")
        schema.metadata.create_all(connection, tables=schema.tables)
        install_sqlite_username_guards(connection)
    return path, engine


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name", help="Name of a dedicated isolated development directory")
    parser.add_argument("--creator-id", type=int, help="Provision a fictional social creator you are authorized to own")
    args = parser.parse_args()
    if args.creator_id is not None and not sys.stdin.isatty():
        parser.error("Use an interactive local terminal for password provisioning.")
    path, engine = prepare(args.name)
    try:
        # The CLI does not issue or authenticate sessions.
        runtime = AudienceRuntime(engine, secrets.token_bytes(32), ("http://127.0.0.1:3000",), loopback_http=True)
        count = seed(runtime)
        print(f"Persistent fictional audience: {count}; development data: {path.parent}")
        if args.creator_id is not None:
            password = getpass("New fictional demo creator password (hidden): ")
            if password != getpass("Repeat password (hidden): "):
                raise ValueError("Passwords did not match.")
            name = provision_creator(runtime, args.creator_id, password)
            print(f"Provisioned fictional creator @{name}.")
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
