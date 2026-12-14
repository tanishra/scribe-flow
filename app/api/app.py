"""FastAPI application assembly and lifespan."""

from __future__ import annotations

import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

from ..container import get_container
from ..database import create_db_and_tables, engine
from ..graph.checkpoint import aclose_checkpointer
from ..health import router as health_router
from ..middleware import RequestIDMiddleware, RequestSizeLimitMiddleware
from ..migrate import run_migrations
from ..observability import (
    instrument_app,
    instrument_database,
    setup_observability,
    shutdown_tracing,
)
from ..observability.metrics import observe_http
from ..observability.router import router as metrics_router
from ..rate_limit import limiter
from ..services import storage_service
from ..services.logging_service import (
    logger,
    reset_log_context,
    set_log_context,
)
from ..settings import get_settings
from .routes import api_router

settings = get_settings()
setup_observability("authograph-api")


class CORSStaticFiles(StaticFiles):
    async def get_response(self, path: str, scope):
        response = await super().get_response(path, scope)
        response.headers["Access-Control-Allow-Origin"] = "*"
        response.headers["Access-Control-Allow-Methods"] = "*"
        response.headers["Access-Control-Allow-Headers"] = "*"
        return response


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting AuthoGraph in %s mode", settings.environment)
    instrument_database(engine)
    get_container()

    # SQLite is the local-development path. Postgres schema changes go through
    # Alembic, and multiple Gunicorn workers must not race on CREATE TABLE.
    if settings.database_url.startswith("sqlite"):
        create_db_and_tables()
        try:
            run_migrations()
        except Exception as exc:
            logger.error("Schema migration failed during startup: %s", exc)

    yield
    await get_container().queue.close()
    await aclose_checkpointer()
    shutdown_tracing()


def create_app() -> FastAPI:
    app = FastAPI(
        title="AuthoGraph AI API",
        description=(
            "A production-grade API for generating high-impact blogs using "
            "LangGraph and AI agents."
        ),
        version="1.0.0",
        lifespan=lifespan,
    )

    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

    @app.middleware("http")
    async def log_requests(request: Request, call_next):
        started = time.perf_counter()
        route = request.url.path
        tokens = set_log_context(route=route)
        status_code = 500
        try:
            response = await call_next(request)
            status_code = response.status_code
            response.headers.setdefault("X-Content-Type-Options", "nosniff")
            response.headers.setdefault("X-Frame-Options", "DENY")
            response.headers.setdefault(
                "Referrer-Policy",
                "strict-origin-when-cross-origin",
            )
            response.headers.setdefault(
                "Permissions-Policy",
                "geolocation=(), microphone=(), camera=()",
            )
            if settings.is_production:
                response.headers.setdefault(
                    "Strict-Transport-Security",
                    "max-age=31536000; includeSubDomains",
                )
            return response
        finally:
            duration = time.perf_counter() - started
            matched = request.scope.get("route")
            metric_route = getattr(matched, "path", None) or "<unmatched>"
            observe_http(
                request.method,
                metric_route,
                status_code,
                duration,
            )
            request_state = request.scope.get("state") or {}
            tokens.extend(
                set_log_context(
                    status=status_code,
                    user_id=request_state.get("user_id"),
                )
            )
            if route not in {"/healthz", "/readyz", "/metrics"}:
                logger.info(
                    "request.completed",
                    extra={
                        "event": "request.completed",
                        "method": request.method,
                        "path": route,
                        "route": metric_route,
                        "status_code": status_code,
                        "duration_ms": round(duration * 1000, 2),
                    },
                )
            reset_log_context(tokens)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.add_middleware(
        RequestSizeLimitMiddleware,
        max_bytes=settings.max_request_bytes,
    )
    app.add_middleware(RequestIDMiddleware)

    storage_service.ensure_dirs()
    app.mount(
        "/static/profiles",
        CORSStaticFiles(directory=str(storage_service.PROFILE_ROOT)),
        name="profiles",
    )

    app.include_router(health_router)
    app.include_router(metrics_router)
    app.include_router(api_router)
    instrument_app(app)
    return app


app = create_app()
