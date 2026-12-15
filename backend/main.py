import logging
import os
import threading
from contextlib import asynccontextmanager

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
from backend.api.onboarding_routes import router as onboarding_router
from backend.api.sim_routes import router as sim_router
from backend.api.enterprise_routes import router as enterprise_router
from backend.api.internal_bridge import router as internal_router
from backend.api.instagram_routes import router as instagram_router

from backend.core.config import settings
from backend.database.audience_runtime import AudienceRuntime
from backend.database.sim_db import engine as legacy_sim_engine, get_sim_db, init_sim_db
from backend.database.core_db import (
    CoreBase,
    CoreSessionLocal,
    core_engine,
)

# Register core database models.
from backend.models import core_models  # noqa: F401


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings.static_dir.mkdir(parents=True, exist_ok=True)
    mode = os.getenv("DEALSENSE_DB_MODE", "sqlite")
    if mode not in {"sqlite", "postgresql"}:
        raise RuntimeError("DEALSENSE_DB_MODE must be sqlite or postgresql.")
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


@app.exception_handler(RequestValidationError)
async def private_request_validation(request: Request, error: RequestValidationError):
    if request.url.path.startswith(("/api/accounts/", "/api/community/", "/api/monitoring/", "/api/onboarding/")):
        return JSONResponse(status_code=422, content={"detail": "One or more submitted fields are invalid."},
                            headers={"Cache-Control": "no-store"})
    return await request_validation_exception_handler(request, error)


@app.middleware("http")
async def enforce_integration_read_only(request: Request, call_next):
    path = request.url.path
    if path.startswith("/api/internal/"):
        return JSONResponse(status_code=501, content={"detail": "Legacy ingestion is disabled. Use the consent gateway."})
    audience_runtime = getattr(request.app.state, "audience_runtime", None)
    origins = audience_runtime.platform_origins if audience_runtime is not None else {}
    if origins and request.method != "OPTIONS":
        parts = path.strip("/").split("/")
        platform = None
        if len(parts) >= 3 and parts[0] == "api":
            if parts[1] in {"accounts", "monitoring"} and parts[2] in origins:
                platform = parts[2]
            elif parts[1] == "community":
                platform = "social"
            elif parts[1:3] == ["accounts", "link"]:
                return JSONResponse(status_code=404, content={"detail": "Use cross-platform creator linking."})
        if platform and request.headers.get("origin") != origins[platform]:
            return JSONResponse(status_code=403, content={"detail": "This action belongs to the other platform."},
                                headers={"Cache-Control": "no-store"})
    if audience_runtime is not None and path.startswith("/api/enterprise/"):
        return JSONResponse(status_code=501, content={"detail": "This workflow is unavailable in the audience milestone."})
    if getattr(request.app.state, "pg_runtime", None) is not None:
        if path.startswith(("/api/enterprise/", "/api/sim/auth/")):
            return JSONResponse(status_code=501, content={
                "detail": "This feature is unavailable in PostgreSQL foundation mode."
            })
        if request.method not in {"GET", "HEAD", "OPTIONS"} and not (
            request.method == "POST" and path.startswith("/api/instagram/")
        ):
            return JSONResponse(status_code=501, content={"detail": "PostgreSQL foundation mode is read-only."})
    return await call_next(request)


# Keep CORS outside the read-only guard so browsers can read its rejection responses.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-DealSense-Intent", "X-CSRF-Token", "X-DealSense-Account", "Last-Event-ID"],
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
app.include_router(account_router)
app.include_router(audience_router)
app.include_router(monitoring_router)
app.include_router(onboarding_router)
app.include_router(enterprise_router)
app.include_router(internal_router)
app.include_router(instagram_router)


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
    core_db = CoreSessionLocal()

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

    finally:
        core_db.close()