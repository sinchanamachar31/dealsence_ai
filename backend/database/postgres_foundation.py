"""Target guard and Alembic entry points for the offline PostgreSQL foundation."""
from pathlib import Path
import re

from alembic import command
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import text

ROOT = Path(__file__).resolve().parents[2]
MIGRATIONS = ROOT / "backend/postgres_migrations"
REVISION = "ds02f3b_0001"
SCHEMAS = ("instagram_sim", "dealsense_core")
TARGET = re.compile(r"dealsense_ds02f3_test_(\d{8}t\d{6}z_[a-f0-9]{8})", re.ASCII)
ROLE_TYPES = ("migration", "social_owner", "core_owner", "social", "core", "audit")
MARKER = "DealSense DS-02F.3B-R disposable foundation: "
FOUNDATION = {
    "instagram_sim": ("creator_profiles", "username_claims", "content", "comments",
                      "comment_revisions", "activity_events"),
    "dealsense_core": ("enterprises", "promotions", "creator_promotion_listings",
                      "migration_imports"),
}


def target_roles(name):
    match = TARGET.fullmatch(name)
    if not match:
        raise ValueError("The database name is outside the approved disposable namespace.")
    suffix = match.group(1)
    return {kind: f"ds_{kind}_{suffix}" for kind in ROLE_TYPES}


def assert_target(connection, *, allow_downgrade=False):
    if connection.dialect.name != "postgresql" or connection.dialect.driver != "psycopg2":
        raise RuntimeError("Use the approved PostgreSQL Psycopg2 dialect.")
    row = connection.execute(text("""
        SELECT current_database() AS name, host(inet_server_addr()) AS host,
               inet_server_port() AS port, pg_get_userbyid(datdba) AS owner,
               shobj_description(oid, 'pg_database') AS marker
        FROM pg_catalog.pg_database WHERE datname=current_database()
    """)).mappings().one()
    roles = target_roles(row["name"])
    if (row["host"], row["port"], row["owner"], row["marker"]) != (
        "127.0.0.1", 5432, roles["migration"], MARKER + row["name"]
    ):
        raise RuntimeError("Disposable endpoint, database ownership or provenance did not match.")
    if allow_downgrade and connection.execute(text(
        "SELECT obj_description(oid,'pg_namespace') FROM pg_namespace WHERE nspname='dealsense_core'"
    )).scalar() != "DS-02F.3B-R downgrade rehearsal only":
        raise RuntimeError("Downgrade is restricted to the designated rehearsal target.")
    return roles


def quote(connection, identifier):
    return connection.dialect.identifier_preparer.quote_identifier(identifier)


def current_revision(connection):
    return MigrationContext.configure(
        connection, opts={"version_table_schema": "dealsense_core"}
    ).get_current_revision()


def migrate(connection, *, downgrade=False, revision=REVISION):
    """Caller supplies a connection inside its own transaction."""
    if not connection.in_transaction():
        raise RuntimeError("Migration requires an explicit outer transaction.")
    roles = assert_target(connection, allow_downgrade=downgrade)
    config = Config()
    config.set_main_option("script_location", str(MIGRATIONS))
    config.attributes.update(connection=connection, target_roles=roles, allow_downgrade=downgrade)
    connection.exec_driver_sql(f"SET LOCAL ROLE {quote(connection, roles['migration'])}")
    if downgrade:
        command.downgrade(config, "base")
    else:
        command.upgrade(config, revision)
    connection.exec_driver_sql("RESET ROLE")
