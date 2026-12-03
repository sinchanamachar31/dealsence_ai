
import os

from dotenv import load_dotenv
from sqlalchemy import create_engine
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


def init_sim_db():
    """Create simulation database tables."""
    from backend.models import sim_models  # noqa: F401

    Base.metadata.create_all(bind=engine)


def get_sim_db():
    db = SessionLocal()

    try:
        yield db
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
