
import os

from dotenv import load_dotenv
from sqlalchemy import JSON, String, create_engine, inspect, text
from sqlalchemy.orm import declarative_base, sessionmaker

load_dotenv()


SIM_DATABASE_URL = os.getenv(
    "SIM_DATABASE_URL",
    "sqlite:///./dealsense_sim.db",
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
    Base.metadata.create_all(bind=bind_engine)
    migrate_sim_db(bind_engine)


def get_sim_db():
    db = SessionLocal()

    try:
        yield db
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
