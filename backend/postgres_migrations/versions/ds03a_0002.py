
"""Add persistent accounts, verified links and native social interactions."""
from alembic import op

from backend.database.audience_schema import AudienceSchema, SOCIAL
from backend.database.postgres_foundation import assert_target, quote

revision = "ds03a_0002"
down_revision = "ds02f3b_0001"
branch_labels = None
depends_on = None


def upgrade():
    connection = op.get_bind()
    roles = assert_target(connection)
    marker = connection.exec_driver_sql("""
        SELECT obj_description(oid,'pg_namespace') FROM pg_namespace WHERE nspname='dealsense_core'
    """).scalar()
    if marker != "DealSense DS-03A disposable verification":
        raise RuntimeError("DS-03A migration requires a newly designated DS-03A disposable target.")
    schema = AudienceSchema(postgres=True)
    schema.metadata.create_all(connection, tables=schema.tables, checkfirst=False)
    guard_username_namespace(connection, roles)
    for table in schema.tables:
        owner = "social_owner" if table.schema == SOCIAL else "core_owner"
        qualified = f"{table.schema}.{table.name}"
        connection.exec_driver_sql(f"ALTER TABLE {qualified} OWNER TO {quote(connection, roles[owner])}")
        connection.exec_driver_sql(f"REVOKE ALL ON TABLE {qualified} FROM PUBLIC")


def guard_username_namespace(connection, roles):
    # Serialize claims to the same normalized name even when writers use different tables.
    connection.exec_driver_sql("""
        CREATE FUNCTION instagram_sim.ds03a_guard_username() RETURNS trigger
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
        BEGIN
            IF NEW.username_key COLLATE "C" !~ '^[a-z0-9_.]{1,64}$' THEN
                RAISE EXCEPTION 'Invalid normalized username' USING ERRCODE = '23514';
            END IF;
            PERFORM pg_catalog.pg_advisory_xact_lock(pg_catalog.hashtextextended(NEW.username_key, 3102));
            IF (TG_TABLE_NAME = 'audience_username_claims' AND EXISTS (
                SELECT FROM instagram_sim.username_claims WHERE username_key = NEW.username_key))
               OR (TG_TABLE_NAME = 'username_claims' AND EXISTS (
                SELECT FROM instagram_sim.audience_username_claims WHERE username_key = NEW.username_key)) THEN
                RAISE EXCEPTION 'Username already claimed' USING ERRCODE = '23505';
            END IF;
            RETURN NEW;
        END
        $$
    """)
    for table in ("audience_username_claims", "username_claims"):
        connection.exec_driver_sql(f"""
            CREATE TRIGGER ds03a_unique_username BEFORE INSERT OR UPDATE OF username_key
            ON instagram_sim.{table} FOR EACH ROW EXECUTE FUNCTION instagram_sim.ds03a_guard_username()
        """)
    connection.exec_driver_sql("REVOKE ALL ON FUNCTION instagram_sim.ds03a_guard_username() FROM PUBLIC")
    owner = quote(connection, roles["social_owner"])
    connection.exec_driver_sql(f"ALTER FUNCTION instagram_sim.ds03a_guard_username() OWNER TO {owner}")


def downgrade():
    raise RuntimeError("Keep the migration forward-only and restore the disposable pre-migration backup if needed.")
