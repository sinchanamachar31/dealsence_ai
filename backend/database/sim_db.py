
import os
from contextlib import closing

from dotenv import load_dotenv
from fastapi import HTTPException, Request
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy import JSON, String, create_engine, event, inspect, text
from sqlalchemy.orm import Session, declarative_base, sessionmaker

from backend.database.creator_roster import ROSTER_COLUMNS

load_dotenv()


SIM_DATABASE_URL = os.getenv(
    "SIM_DATABASE_URL",
    "sqlite:///./.local/dealsense-data/dealsense_sim.dev.db",
)


engine_options = {}

if SIM_DATABASE_URL.startswith("sqlite"):
    engine_options["connect_args"] = {
        "check_same_thread": False
    }
else:
    engine_options["pool_pre_ping"] = True
    engine_options["pool_recycle"] = 1800


engine = create_engine(
    SIM_DATABASE_URL,
    **engine_options,
)

def configure_sqlite_connection(connection):
    """Set and verify enforcement outside a SQLite transaction."""
    with closing(connection.cursor()) as cursor:
        for pragma in ("foreign_keys", "recursive_triggers"):
            cursor.execute(f"PRAGMA {pragma}=ON")
            if cursor.execute(f"PRAGMA {pragma}").fetchone() != (1,):
                raise RuntimeError(f"SQLite requires {pragma}=ON for simulation writes")


def _configure_sqlite_checkout(connection, _record, _proxy):
    configure_sqlite_connection(connection)


def _configure_sim_engine(bind_engine):
    if bind_engine.dialect.name == "sqlite" and not event.contains(
        bind_engine, "checkout", _configure_sqlite_checkout
    ):
        event.listen(bind_engine, "checkout", _configure_sqlite_checkout)


_configure_sim_engine(engine)


SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine,
)

Base = declarative_base()


SIM_CREATOR_MIGRATION_COLUMNS = (
    ("audience_age", JSON),
    ("audience_gender_distribution", JSON),
    ("audience_location", JSON),
    ("previous_brand_collaborations", JSON),
    ("data_source", String),
)


def migrate_sim_db(target_engine=None) -> list[str]:
    """Safely add missing Instagram creator metadata columns to existing databases."""
    bind_engine = target_engine or engine
    inspector = inspect(bind_engine)
    if not inspector.has_table("sim_creators"):
        return []

    existing_columns = {col["name"] for col in inspector.get_columns("sim_creators")}
    added_columns: list[str] = []

    with bind_engine.begin() as conn:
        for col_name, col_type in SIM_CREATOR_MIGRATION_COLUMNS:
            if col_name in existing_columns:
                continue
            compiled_type = col_type().compile(dialect=bind_engine.dialect)
            conn.execute(
                text(f"ALTER TABLE sim_creators ADD COLUMN {col_name} {compiled_type}")
            )
            added_columns.append(col_name)
        for col_name, definition in ROSTER_COLUMNS.items():
            if col_name not in existing_columns:
                conn.execute(text(f"ALTER TABLE sim_creators ADD COLUMN {col_name} {definition}"))
                added_columns.append(col_name)
        if "data_source" in existing_columns or "data_source" in added_columns:
            conn.execute(
                text(
                    "UPDATE sim_creators SET data_source = 'simulated_instagram' "
                    "WHERE data_source IS NULL"
                )
            )

    return added_columns


def init_sim_db(target_engine=None):
    """Create simulation database tables and apply idempotent schema migrations."""
    from backend.models import sim_models  # noqa: F401

    bind_engine = target_engine or engine
    _configure_sim_engine(bind_engine)
    is_sqlite = bind_engine.dialect.name == "sqlite"
    if is_sqlite:
        from backend.services.username_registry import (
            HARDENING_TRIGGERS, TRIGGERS, verify_hardened_creator_registry,
        )

        # A completed registry must use the backed-up schema upgrade rather
        # than silently gaining new guards at application startup.
        with bind_engine.connect() as connection:
            if inspect(connection).has_table("sim_identity_migrations") and connection.exec_driver_sql(
                "SELECT 1 FROM sim_identity_migrations WHERE version='DS-02B.1C'"
            ).first():
                try:
                    verify_hardened_creator_registry(connection.connection.driver_connection)
                except ValueError as exc:
                    raise RuntimeError("Run the backed-up creator registry schema upgrade before startup") from exc

    Base.metadata.create_all(bind=bind_engine)
    migrate_sim_db(bind_engine)
    if is_sqlite:
        with bind_engine.begin() as connection:
            connection.exec_driver_sql("BEGIN IMMEDIATE")
            for trigger in (*TRIGGERS, *HARDENING_TRIGGERS):
                connection.exec_driver_sql(trigger)


def get_sim_db(request: Request):
    runtime = getattr(request.app.state, "pg_runtime", None)
    if runtime is not None:
        try:
            with runtime.social_session() as session:
                yield session
        except SQLAlchemyError:
            raise HTTPException(status_code=503, detail="PostgreSQL foundation query failed.") from None
        return
    runtime = getattr(request.app.state, "audience_runtime", None)
    if runtime is not None:
        db = Session(runtime.engine)
        try:
            yield db
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()
        return
    db = SessionLocal()

    try:
        yield db
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
