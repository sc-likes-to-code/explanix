"""Explanix API entry point.

Run locally:  uvicorn app.main:app --reload --port 8000
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import __version__
from app.api.v1.routes import router as v1_router
from app.core.config import Settings, get_settings
from app.core.container import Container, build_container
from app.core.errors import register_exception_handlers
from app.core.logging import configure_logging, get_logger
from app.schemas.dashboard import HealthResponse
from app.websocket.learning_ws import router as ws_router

logger = get_logger(__name__)


def create_app(settings: Settings | None = None, container: Container | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level, settings.log_json)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.container = container or build_container(settings)
        c: Container = app.state.container
        logger.info(
            "startup",
            extra={
                "environment": settings.environment.value,
                "database": c.repo.name,
                "ai_provider": c.provider.name,
                "auth_mode": settings.auth_mode.value,
            },
        )
        yield
        await c.repo.close()

    app = FastAPI(
        title=settings.app_name,
        version=__version__,
        lifespan=lifespan,
        docs_url=None if settings.is_production else "/docs",
        redoc_url=None,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
    )
    register_exception_handlers(app)

    @app.get("/health", response_model=HealthResponse, tags=["health"])
    async def health() -> HealthResponse:
        return HealthResponse(status="ok", service=settings.app_name, version=__version__, environment=settings.environment.value)

    app.include_router(v1_router, prefix="/api/v1")
    app.include_router(ws_router)
    return app


app = create_app()
