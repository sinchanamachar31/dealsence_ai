"""Permanent simulation username namespace and shared creator lookup."""

import re

from sqlalchemy import func, inspect, or_, select
from sqlalchemy.dialects import sqlite
from sqlalchemy.schema import CreateIndex, CreateTable

from backend.database.creator_roster import HANDLE_PATTERN
from backend.models.sim_models import SimCreator, SimUsername

_ID = re.compile(r"(?:ig_sim_)?([0-9]+)", re.ASCII | re.IGNORECASE)

# Install with the schema, including when upgrading a SQLite file that already
# has the ORM tables. Canonical inserts must agree with the displayed handle.
TRIGGERS = (
    """CREATE TRIGGER IF NOT EXISTS sim_username_insert_guard
       BEFORE INSERT ON sim_usernames BEGIN
         SELECT CASE WHEN EXISTS (
           SELECT 1 FROM sim_usernames WHERE username_key=NEW.username_key
         ) THEN RAISE(ABORT, 'Username claim already exists') END;
         SELECT CASE WHEN NOT EXISTS (
           SELECT 1 FROM sim_creators WHERE id=NEW.creator_id
         ) THEN RAISE(ABORT, 'Username owner does not exist') END;
         SELECT CASE WHEN NEW.canonical AND NOT EXISTS (
           SELECT 1 FROM sim_creators WHERE id=NEW.creator_id AND handle='@' || NEW.username_key
         ) THEN RAISE(ABORT, 'Canonical username must match creator handle') END;
         SELECT CASE WHEN EXISTS (
           SELECT 1 FROM sim_creators WHERE id<>NEW.creator_id
           AND (lower(handle)='@' || NEW.username_key OR lower(previous_handle)='@' || NEW.username_key)
         ) THEN RAISE(ABORT, 'Username already belongs to another creator') END;
       END""",
    """CREATE TRIGGER IF NOT EXISTS sim_username_permanent
       BEFORE DELETE ON sim_usernames BEGIN
         SELECT RAISE(ABORT, 'Username claims are permanent');
       END""",
    """CREATE TRIGGER IF NOT EXISTS sim_username_claim_update_guard
       BEFORE UPDATE ON sim_usernames BEGIN
         SELECT RAISE(ABORT, 'Use an explicit username migration to change claims');
       END""",
    """CREATE TRIGGER IF NOT EXISTS sim_username_creator_insert_guard
       BEFORE INSERT ON sim_creators WHEN EXISTS (
         SELECT 1 FROM sim_usernames WHERE creator_id=NEW.id OR username_key IN
           (substr(lower(NEW.handle), 2), substr(lower(NEW.previous_handle), 2))
       ) BEGIN SELECT RAISE(ABORT, 'Creator username already reserved'); END""",
    """CREATE TRIGGER IF NOT EXISTS sim_username_creator_update_guard
       BEFORE UPDATE OF handle, previous_handle ON sim_creators BEGIN
         SELECT CASE WHEN EXISTS (
           SELECT 1 FROM sim_usernames WHERE creator_id=OLD.id AND canonical
           AND NEW.handle IS NOT '@' || username_key
         ) OR EXISTS (
           SELECT 1 FROM sim_usernames WHERE creator_id<>OLD.id AND username_key IN
             (substr(lower(NEW.handle), 2), substr(lower(NEW.previous_handle), 2))
         ) THEN RAISE(ABORT, 'Creator username conflicts with registry') END;
       END""",
    """CREATE TRIGGER IF NOT EXISTS sim_username_creator_delete_guard
       BEFORE DELETE ON sim_creators WHEN EXISTS (
         SELECT 1 FROM sim_usernames WHERE creator_id=OLD.id
       ) BEGIN SELECT RAISE(ABORT, 'Creator owns permanent username claims'); END""",
    """CREATE TRIGGER IF NOT EXISTS sim_username_creator_id_guard
       BEFORE UPDATE OF id ON sim_creators WHEN NEW.id<>OLD.id AND EXISTS (
         SELECT 1 FROM sim_usernames WHERE creator_id=OLD.id
       ) BEGIN SELECT RAISE(ABORT, 'Creator owns permanent username claims'); END""",
)


# SQLite conflict replacement can delete a different row without running its
# delete trigger on raw connections. Check every creator uniqueness constraint
# before the conflict algorithm runs. A whole-row UPDATE also catches ROWID
# writes, which need not fire an UPDATE OF id trigger.
HARDENING_TRIGGERS = (
    """CREATE TRIGGER IF NOT EXISTS sim_username_creator_insert_v2
       BEFORE INSERT ON sim_creators WHEN EXISTS (
         SELECT 1 FROM sim_creators
         WHERE id=NEW.id OR handle=NEW.handle OR login_email=NEW.login_email
       ) OR EXISTS (
         SELECT 1 FROM sim_usernames WHERE username_key IN
           (ltrim(lower(trim(NEW.handle)), '@'), ltrim(lower(trim(NEW.previous_handle)), '@'))
       ) BEGIN SELECT RAISE(ABORT, 'Conflicting creator identity or reserved username'); END""",
    """CREATE TRIGGER IF NOT EXISTS sim_username_creator_update_v2
       BEFORE UPDATE ON sim_creators WHEN NEW.id IS NOT OLD.id OR EXISTS (
         SELECT 1 FROM sim_creators WHERE id<>OLD.id AND
           (handle=NEW.handle OR login_email=NEW.login_email)
       ) OR EXISTS (
         SELECT 1 FROM sim_usernames WHERE creator_id<>OLD.id AND username_key IN
           (ltrim(lower(trim(NEW.handle)), '@'), ltrim(lower(trim(NEW.previous_handle)), '@'))
       ) BEGIN SELECT RAISE(ABORT, 'Conflicting creator identity or reserved username'); END""",
)


def verify_hardened_creator_registry(db):
    """Confirm the versioned guards are installed with the expected definitions."""
    for statement in HARDENING_TRIGGERS:
        name = statement.split()[5]
        stored = db.execute(
            "SELECT sql FROM main.sqlite_master WHERE type='trigger' AND name=?", (name,)
        ).fetchone()
        expected = statement.replace(" IF NOT EXISTS", "", 1)
        if stored != (expected,):
            raise ValueError(f"Missing or unexpected creator identity guard: {name}")


def normalize_username(value):
    if not isinstance(value, str) or not value.isascii():
        return None
    handle = '@' + value.strip().lower().removeprefix('@')
    return handle[1:] if HANDLE_PATTERN.fullmatch(handle) else None


def username_schema_statements():
    table = SimUsername.__table__
    dialect = sqlite.dialect()
    yield str(CreateTable(table, if_not_exists=True).compile(dialect=dialect))
    for index in sorted(table.indexes, key=lambda entry: entry.name):
        yield str(CreateIndex(index, if_not_exists=True).compile(dialect=dialect))
    yield from TRIGGERS
    yield from HARDENING_TRIGGERS


def registry_exists(db):
    connection = db.connection()
    schema = "instagram_sim" if connection.dialect.name == "postgresql" else None
    return inspect(connection).has_table(SimUsername.__tablename__, schema=schema)


def resolve_creator(db, identifier, *, options=(), include_inactive=False):
    """Resolve stable IDs or any registered handle without ambiguous ownership."""
    value = str(identifier or '').strip()
    match = _ID.fullmatch(value)
    query = db.query(SimCreator).options(*options)
    if not include_inactive and match:
        query = query.filter(SimCreator.is_active.is_(True))
    if match:
        digits = match[1].lstrip('0')
        if len(digits) > 19 or not digits or int(digits) > 2**63 - 1:
            return None
        return query.filter(SimCreator.id == int(digits)).one_or_none()
    key = normalize_username(value)
    if key is None:
        return None
    predicates = [
        func.lower(SimCreator.handle) == '@' + key,
        func.lower(SimCreator.previous_handle) == '@' + key,
    ]
    if registry_exists(db):
        predicates.append(SimCreator.id.in_(
            select(SimUsername.creator_id).where(SimUsername.username_key == key)
        ))
    # Include hidden owners in ambiguity detection before enforcing visibility.
    matches = query.filter(or_(*predicates)).limit(2).all()
    if len(matches) == 1 and (include_inactive or matches[0].is_active):
        return matches[0]
    return None
