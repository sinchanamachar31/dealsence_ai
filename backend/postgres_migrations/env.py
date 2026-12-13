"""Alembic entry point restricted to an explicitly guarded offline connection."""
from alembic import context

from backend.database.postgres_foundation import assert_target

options = context.config.attributes
connection = options.get("connection")
if context.is_offline_mode() or connection is None:
    raise RuntimeError("Use the DS-02F.3B-R offline provisioning runner with an explicit connection.")
assert_target(connection, allow_downgrade=options.get("allow_downgrade", False))
context.configure(connection=connection, version_table_schema="dealsense_core",
                  transactional_ddl=True, transaction_per_migration=False)
with context.begin_transaction():
    context.run_migrations()
