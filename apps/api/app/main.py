"""FastAPI Application Entrypoint — COMSATS University Islamabad BS-BDA FYP Management System."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse
from sqlalchemy import text

from app.core.config import Settings, get_settings
from app.core.deps import ensure_session_factory
from app.core.errors import register_exception_handlers
from app.core.middleware import CsrfProtectionMiddleware, SecurityHeadersAndCorrelationMiddleware
from app.db.engine import (
    create_runtime_async_engine,
    create_session_factory,
    ensure_windows_selector_event_loop,
)
from app.modules.academic.router import router as academic_router
from app.modules.admin.router import router as admin_router
from app.modules.auth.router import router as auth_router
from app.modules.documents.router import router as documents_router
from app.modules.feedback_reports.router import router as feedback_reports_router
from app.modules.groups.router import router as groups_router
from app.modules.ideas_proposals.router import router as ideas_proposals_router
from app.modules.milestones_evaluations.router import router as milestones_evaluations_router
from app.modules.progress_grading.router import router as progress_grading_router
from app.modules.similarity_rag.router import router as similarity_rag_router
from app.modules.workflow.router import router as workflow_router


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create and configure the FastAPI application with Psycopg 3 async lifespan."""
    ensure_windows_selector_event_loop()
    cfg = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        engine = create_runtime_async_engine(cfg)
        app.state.engine = engine
        app.state.session_factory = create_session_factory(engine)
        app.state.settings = cfg
        try:
            yield
        finally:
            await engine.dispose()

    app = FastAPI(
        title="COMSATS University Islamabad — BS-BDA FYP Management System API",
        version="1.0.0",
        description=(
            "Production-oriented academic FYP management backend powered by FastAPI, "
            "SQLAlchemy 2.0, Psycopg 3, and Neon PostgreSQL + pgvector."
        ),
        lifespan=lifespan,
        docs_url="/api/docs" if cfg.app_env != "production" else None,
        redoc_url="/api/redoc" if cfg.app_env != "production" else None,
        openapi_url="/api/openapi.json" if cfg.app_env != "production" else None,
    )
    if settings is not None:
        app.dependency_overrides[get_settings] = lambda: cfg

    # Restrictive CORS configured from environment (plus staging Vercel/Render demo subdomains)
    origins = [o.strip() for o in cfg.cors_allowed_origins.split(",") if o.strip()]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_origin_regex=(
            r"^https://[a-z0-9-]+\.(vercel\.app|onrender\.com)$"
            if cfg.app_env == "staging"
            else None
        ),
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "X-CSRF-Token", "X-Correlation-ID", "Authorization"],
    )
    app.add_middleware(CsrfProtectionMiddleware)
    app.add_middleware(SecurityHeadersAndCorrelationMiddleware)

    # Structured RFC 7807 error handlers (never leak stack traces or secrets)
    register_exception_handlers(app)

    # Friendly Root & Docs Redirect + Health & Readiness endpoints (zero infrastructure disclosure)
    @app.get("/", tags=["System"])
    async def root() -> dict[str, str]:
        return {
            "service": "comsats-fyp-api",
            "status": "ok",
            "docs": "/docs",
            "health": "/api/v1/health",
        }

    if cfg.app_env != "production":

        @app.get("/docs", include_in_schema=False)
        async def docs_redirect() -> RedirectResponse:
            return RedirectResponse(url="/api/docs")

    @app.get("/api/v1/health", tags=["System"])
    async def health() -> dict[str, str]:
        return {"status": "ok", "service": "comsats-fyp-api"}

    @app.get("/api/v1/ready", tags=["System"])
    async def readiness(request: Request) -> JSONResponse:
        try:
            factory = ensure_session_factory(request.app)
            async with factory() as db:
                await db.execute(text("SELECT 1"))
            return JSONResponse(status_code=status.HTTP_200_OK, content={"status": "ready"})
        except Exception:
            return JSONResponse(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                content={"status": "unavailable"},
            )

    # Mount all 10 domain routers under /api/v1
    prefix = "/api/v1"
    app.include_router(auth_router, prefix=prefix)
    app.include_router(admin_router, prefix=prefix)
    app.include_router(academic_router, prefix=prefix)
    app.include_router(groups_router, prefix=prefix)
    app.include_router(ideas_proposals_router, prefix=prefix)
    app.include_router(milestones_evaluations_router, prefix=prefix)
    app.include_router(progress_grading_router, prefix=prefix)
    app.include_router(documents_router, prefix=prefix)
    app.include_router(similarity_rag_router, prefix=prefix)
    app.include_router(feedback_reports_router, prefix=prefix)
    app.include_router(workflow_router, prefix=prefix)

    return app


app = create_app()
