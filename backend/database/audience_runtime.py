
"""Explicit opt-in runtime for isolated audience development."""
from contextlib import contextmanager
import os
from pathlib import Path
from urllib.parse import urlsplit

from sqlalchemy import create_engine, event, inspect, make_url

from backend.core.config import PROJECT_ROOT
from backend.database.audience_schema import AudienceSchema, SQLITE_SCHEMAS
from backend.database.monitoring_schema import MonitoringSchema

DEV_ROOT = PROJECT_ROOT / ".local" / "audience-development"


def isolated_path(raw):
    path = Path(raw).resolve()
    if not path.is_relative_to(DEV_ROOT.resolve()) or path.parent == DEV_ROOT.resolve():
        raise ValueError("Audience SQLite databases must be in a dedicated .local/audience-development child directory.")
    return path


def sqlite_engine(path):
    engine = create_engine(f"sqlite:///{path.as_posix()}", hide_parameters=True)

    @event.listens_for(engine, "connect")
    def foreign_keys(connection, _record):
        connection.execute("PRAGMA foreign_keys=ON")
        connection.execute("PRAGMA recursive_triggers=ON")

    return engine.execution_options(schema_translate_map=SQLITE_SCHEMAS)


class AudienceRuntime:
    def __init__(self, engine, secret, origins, *, loopback_http=False):
        self.engine = engine
        postgres = engine.dialect.name == "postgresql"
        self.schema = AudienceSchema(postgres=postgres)
        self.monitoring = MonitoringSchema(self.schema, postgres=postgres)
        self.monitoring_ready = False
        self.secret = secret
        self.loopback_http = loopback_http
        self.origins = frozenset(origins)
        if len(secret) < 32 or not self.origins:
            raise ValueError("Configure an audience signing secret and explicit frontend origins.")
        for origin in self.origins:
            url = urlsplit(origin)
            loopback = url.hostname in {"127.0.0.1", "localhost", "::1"}
            if (not url.hostname or url.username is not None or url.path or url.query or url.fragment
                or url.scheme != ("http" if loopback_http else "https")
                or (loopback_http and not loopback)):
                raise ValueError("Audience origins must be exact HTTPS origins or explicit HTTP loopback origins.")

    @classmethod
    def from_environment(cls, sim_url, core_url, cors_origins):
        raw = os.getenv("DEALSENSE_AUDIENCE_DB")
        if not raw:
            return None
        path = isolated_path(raw)
        for url, file in ((sim_url, path), (core_url, path.with_name("core.sqlite"))):
            parsed = make_url(url)
            if parsed.drivername != "sqlite" or not parsed.database or Path(parsed.database).resolve() != file:
                raise ValueError("Public browsing and audience runtime must use the same isolated local database pair.")
            if not file.is_file():
                raise ValueError("Prepare the isolated audience databases before running the application.")
        origins = os.environ.get("DEALSENSE_AUDIENCE_ORIGINS", "").split(",")
        if not set(cors_origins) <= set(origins):
            raise ValueError("Audience CORS settings must match the explicit trusted frontend origins.")
        runtime = cls(sqlite_engine(path), os.environ.get("DEALSENSE_AUDIENCE_SECRET", "").encode(),
                      origins, loopback_http=os.environ.get("DEALSENSE_AUDIENCE_HTTP") == "loopback")
        with runtime.engine.connect() as connection:
            runtime.schema.metadata.create_all(connection, tables=[runtime.schema.authorizations])
            local = inspect(connection)
            if not all(local.has_table(table.name) for table in runtime.schema.tables):
                raise ValueError("The isolated audience schema has not been prepared.")
            runtime.monitoring_ready = runtime.monitoring.installed(connection)
        return runtime

    @contextmanager
    def transaction(self, *, write=False):
        with self.engine.begin() as connection:
            if write and self.engine.dialect.name == "sqlite":
                connection.exec_driver_sql("BEGIN IMMEDIATE")
            yield connection
