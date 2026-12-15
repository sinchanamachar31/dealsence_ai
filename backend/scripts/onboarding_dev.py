"""Install the split-platform onboarding tables in an existing isolated demo."""
import argparse

from sqlalchemy import inspect

from backend.scripts.monitoring_dev import open_demo


def migrate(runtime):
    with runtime.transaction(write=True) as connection:
        if not runtime.monitoring.installed(connection):
            raise RuntimeError("Install the explicit monitoring migration first.")
        schema = runtime.schema
        schema.metadata.create_all(connection, tables=[schema.onboarding_handoff, schema.commercial])
        columns = {column["name"] for column in inspect(connection).get_columns(schema.onboarding_handoff.name)}
        # Preserve earlier pending rows. The API will refuse to use unbound transactions.
        if "creator_id" not in columns:
            connection.exec_driver_sql(
                "ALTER TABLE creator_onboarding_handoffs ADD COLUMN creator_id INTEGER REFERENCES sim_creators(id)"
            )
        if "policy_version" not in columns:
            connection.exec_driver_sql("ALTER TABLE creator_onboarding_handoffs ADD COLUMN policy_version INTEGER")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("demo", help="Existing named isolated audience demo")
    args = parser.parse_args()
    if not args.demo or any(c not in "abcdefghijklmnopqrstuvwxyz0123456789-_" for c in args.demo):
        parser.error("Use the simple name of an existing isolated demo.")
    runtime = open_demo(args.demo)
    try:
        migrate(runtime)
    finally:
        runtime.engine.dispose()
    print("Isolated onboarding migration complete.")


if __name__ == "__main__":
    main()
