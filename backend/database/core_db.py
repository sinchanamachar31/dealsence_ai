import os

from dotenv import load_dotenv
from sqlalchemy import create_engine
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