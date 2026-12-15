import os

from dotenv import load_dotenv
from sqlalchemy import create_engine, event
from sqlalchemy.orm import declarative_base, sessionmaker

load_dotenv()


# Core database must have its own connection URL.
DEALSENSE_DATABASE_URL = (
    os.getenv("DEALSENSE_DATABASE_URL")
    or os.getenv("CORE_DATABASE_URL")
    or "sqlite:///./.local/dealsense-data/dealsense_core.dev.db"
)


# SQLite requires this option for FastAPI's request handling.
engine_options = {}

if DEALSENSE_DATABASE_URL.startswith("sqlite"):
    engine_options["connect_args"] = {
        "check_same_thread": False
    }
else:
    engine_options["pool_pre_ping"] = True
    engine_options["pool_recycle"] = 1800


core_engine = create_engine(
    DEALSENSE_DATABASE_URL,
    **engine_options,
)

if core_engine.dialect.name == "sqlite":
    @event.listens_for(core_engine, "connect")
    def enforce_core_foreign_keys(connection, _record):
        connection.execute("PRAGMA foreign_keys=ON")
        if connection.execute("PRAGMA foreign_keys").fetchone() != (1,):
            raise RuntimeError("SQLite foreign keys unavailable")


CoreSessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=core_engine,
)

CoreBase = declarative_base()


def get_core_db():
    db = CoreSessionLocal()

    try:
        yield db
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()