import logging
import os
import threading
from contextlib import asynccontextmanager
from urllib.parse import urlsplit

from fastapi import Depends, FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from backend.api.audience_accounts import router as account_router
from backend.api.audience_social import router as audience_router
from backend.api.monitoring_routes import router as monitoring_router
from backend.api.sim_routes import router as sim_router
from backend.api.enterprise_routes import router as enterprise_router
from backend.api.demand_routes import router as demand_router
from backend.api.campaign_routes import router as campaign_router
from backend.api.analytics_routes import router as analytics_router
from backend.api.internal_bridge import router as internal_router
from backend.api.creator_routes import router as creator_router
from backend.api.match_routes import router as match_router
from backend.api.instagram_routes import router as instagram_router
from backend.api.studio_routes import router as studio_router
from backend.api.authorization_routes import router as authorization_router

from backend.core.config import settings
from backend.database.audience_runtime import AudienceRuntime
from backend.database.sim_db import engine as legacy_sim_engine, get_sim_db, init_sim_db
from backend.database.core_db import (
    CoreBase,
    core_engine,
    get_core_db,
)

# Register core database models.
from backend.models import core_models  # noqa: F401


_POSTGRES_READ_ONLY_POSTS = frozenset({
    "/api/instagram/analyze-product",
    "/api/instagram/recommend",
    "/api/instagram/compare",
    "/api/instagram/optimize-campaign",
    "/api/instagram/predict-campaign",
    "/api/instagram/performance-intelligence",
    "/api/instagram/studio/recommend",
})


def _is_postgres_read_only_post(path: str) -> bool:
    if path in _POSTGRES_READ_ONLY_POSTS:
        return True
    parts = path.strip("/").split("/")
    return (
        len(parts) == 5
        and parts[:3] == ["api", "instagram", "creators"]
        and bool(parts[3])
        and parts[4] in {"analyze", "performance-intelligence"}
    )


def _validate_runtime_configuration(mode: str) -> None:
    environment = settings.app_env.strip().lower()
    if environment in {"development", "dev", "test", "testing"}:
        return
    if mode != "postgresql":
        raise RuntimeError("SQLite is restricted to local development and tests.")

    def is_secure_origin(origin: str) -> bool:
        try:
            parsed = urlsplit(origin)
            parsed.port
        except ValueError:
            return False
        return (
            parsed.scheme == "https"
            and bool(parsed.hostname)
            and "*" not in parsed.netloc
            and parsed.hostname.lower() not in {"localhost", "127.0.0.1", "::1"}
            and parsed.username is None
            and parsed.password is None
            and not parsed.path
            and not parsed.query
            and not parsed.fragment
        )

    if not settings.cors_origins or not all(is_secure_origin(origin) for origin in settings.cors_origins):
        raise RuntimeError("Deployed CORS origins must be explicit HTTPS origins.")
    if len(os.getenv("DEALSENSE_STUDIO_READ_TOKEN", "").strip()) < 32:
        raise RuntimeError("Configure a high-entropy Studio read token in the backend secret manager.")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings.static_dir.mkdir(parents=True, exist_ok=True)
    mode = os.getenv("DEALSENSE_DB_MODE", "sqlite")
    if mode not in {"sqlite", "postgresql"}:
        raise RuntimeError("DEALSENSE_DB_MODE must be sqlite or postgresql.")
    _validate_runtime_configuration(mode)
    if mode == "postgresql":
        from backend.database.postgres_integration import Runtime

        runtime = Runtime.from_environment()
        try:
            runtime.validate()
            _app.state.pg_runtime = runtime
            yield
        finally:
            _app.state.pg_runtime = None
            runtime.close()
        return
    if legacy_sim_engine.dialect.name != "sqlite" or core_engine.dialect.name != "sqlite":
        raise RuntimeError("Legacy mode accepts SQLite database URLs only.")

    runtime = AudienceRuntime.from_environment(legacy_sim_engine.url, core_engine.url, settings.cors_origins)
    if runtime is not None:
        try:
            _app.state.audience_runtime = runtime
            yield
        finally:
            _app.state.audience_runtime = None
            runtime.engine.dispose()
        return

    # Initialize simulation database.
    init_sim_db()

    # Initialize core database.
    CoreBase.metadata.create_all(bind=core_engine)

    # Optional non-blocking AI engine & MiniLM warmup during startup.
    if settings.preload_ai_engine:
        def _warmup_worker() -> None:
            try:
                from backend.services.instagram_ai_bridge import preload_ai_engine

                preload_ai_engine(preload_instagram_cache=True)
            except Exception as exc:
                logging.getLogger(__name__).warning("Optional AI preload skipped: %s", exc)

        threading.Thread(target=_warmup_worker, name="dealsense-ai-preload", daemon=True).start()

    yield


app = FastAPI(
    title="DealSense AI Backend",
    version="1.0.0",
    lifespan=lifespan,
)


def _request_path(request: Request) -> str:
    route_path = getattr(request.scope.get("route"), "path", None)
    if isinstance(route_path, str):
        return route_path
    path = request.scope.get("path")
    if not isinstance(path, str):
        path = request.url.path
    root_path = request.scope.get("root_path")
    if isinstance(root_path, str):
        root_path = root_path.rstrip("/")
        if root_path and path.startswith(root_path + "/"):
            return path[len(root_path):]
    return path


@app.exception_handler(RequestValidationError)
async def private_request_validation(request: Request, error: RequestValidationError):
    path = _request_path(request)
    if path.startswith(("/api/accounts/", "/api/community/", "/api/monitoring/", "/api/instagram/studio/")):
        return JSONResponse(status_code=422, content={"detail": "One or more submitted fields are invalid."},
                            headers={"Cache-Control": "no-store"})
    return await request_validation_exception_handler(request, error)


@app.middleware("http")
async def enforce_integration_read_only(request: Request, call_next):
    path = _request_path(request)
    protected = any(getattr(request.app.state, key, None) is not None
                    for key in ("pg_runtime", "audience_runtime"))
    if protected and (path == "/api/match" or path.startswith(("/api/match/", "/api/creator/"))):
        return JSONResponse(status_code=501, content={"detail": "Legacy workflows are disabled in this mode."})
    if path.startswith("/api/internal/"):
        return JSONResponse(status_code=501, content={"detail": "Legacy ingestion is disabled. Use the consent gateway."})
    if getattr(request.app.state, "pg_runtime", None) is not None:
        if path.startswith(("/api/enterprise/", "/api/sim/auth/")):
            return JSONResponse(status_code=501, content={
                "detail": "This feature is unavailable in PostgreSQL foundation mode."
            })
        if request.method not in {"GET", "HEAD", "OPTIONS"} and not (
            request.method == "POST" and _is_postgres_read_only_post(path)
        ):
            return JSONResponse(status_code=501, content={"detail": "PostgreSQL foundation mode is read-only."})
    return await call_next(request)


# Keep CORS outside the read-only guard so browsers can read its rejection responses.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-DealSense-Intent", "X-CSRF-Token", "Last-Event-ID"],
)


# Static files directory.
settings.static_dir.mkdir(parents=True, exist_ok=True)

app.mount(
    "/static",
    StaticFiles(directory=str(settings.static_dir)),
    name="static",
)


# Register API routers.
app.include_router(sim_router)
app.include_router(creator_router)
app.include_router(match_router)
app.include_router(account_router)
app.include_router(audience_router)
app.include_router(monitoring_router)
app.include_router(enterprise_router)
app.include_router(demand_router)
app.include_router(campaign_router)
app.include_router(analytics_router)
app.include_router(internal_router)
app.include_router(instagram_router)
app.include_router(studio_router)
app.include_router(authorization_router)


@app.get("/")
def health_check():
    return {
        "status": "ok",
        "service": "DealSense AI Backend",
    }


@app.get("/health")
def readiness_check(
    request: Request,
    sim_db: Session = Depends(get_sim_db),
    core_db: Session = Depends(get_core_db),
):
    runtime = getattr(request.app.state, "pg_runtime", None)
    if runtime is not None:
        try:
            sim_db.execute(text("SELECT 1"))
            with runtime.connection("core") as conn:
                conn.exec_driver_sql("SELECT 1")
        except SQLAlchemyError:
            raise HTTPException(status_code=503, detail="PostgreSQL foundation is unavailable.") from None
        return {"status": "ok", "database_mode": "postgresql", "simulation_database": "connected",
                "core_database": "connected", "read_only": True}
    runtime = getattr(request.app.state, "audience_runtime", None)
    if runtime is not None:
        try:
            with runtime.engine.connect() as connection:
                connection.execute(text("SELECT 1"))
        except SQLAlchemyError:
            raise HTTPException(status_code=503, detail="Audience database is unavailable.") from None
        return {
            "status": "ok",
            "database_mode": "sqlite",
            "simulation_database": "connected",
            "core_database": "connected",
            "audience_runtime": True,
        }
    try:
        sim_db.execute(text("SELECT 1"))
        core_db.execute(text("SELECT 1"))

        return {
            "status": "ok",
            "simulation_database": "connected",
            "core_database": "connected",
        }

    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="One or more database connections failed.",
        ) from exc
