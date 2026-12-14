
"""Social consent authority and durable core comment ingestion."""
from alembic import op

from backend.database.audience_schema import AudienceSchema, SOCIAL
from backend.database.monitoring_schema import MARKER, MonitoringSchema, REVISION
from backend.database.postgres_foundation import assert_target, quote

revision = REVISION
down_revision = "ds03a_0002"
branch_labels = None
depends_on = None


def upgrade():
    db = op.get_bind()
    roles = assert_target(db)
    marker = db.exec_driver_sql("""
        SELECT obj_description(oid, 'pg_namespace') FROM pg_namespace WHERE nspname='dealsense_core'
    """).scalar()
    if marker != MARKER:
        raise RuntimeError("Use a newly designated DS-03B/DS-04 disposable target.")
    schema = MonitoringSchema(AudienceSchema(postgres=True), postgres=True)
    schema.metadata.create_all(db, tables=schema.tables, checkfirst=False)
    for table in schema.tables:
        owner = quote(db, roles["social_owner" if table.schema == SOCIAL else "core_owner"])
        db.exec_driver_sql(f"ALTER TABLE {table.fullname} OWNER TO {owner}")
        db.exec_driver_sql(f"REVOKE ALL ON TABLE {table.fullname} FROM PUBLIC")


def downgrade():
    raise RuntimeError("Restore the disposable pre-migration backup to roll back this forward-only revision.")
