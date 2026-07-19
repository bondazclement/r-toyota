"""Fabrique de l'application FastAPI de l'hôte web (SPEC §3.3, §10)."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI

from app import auth, db, ingest, instruments
from app.config import Settings, get_settings
from app.logging import configure_logging
from app.observability import install_observability

API_PREFIX = "/api/v1"


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings)
    if settings.env == "prod":
        # Échec franc au démarrage plutôt que des 500 au premier login.
        settings.require_secret()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        # La factory de sessions vit dans app.state ; les routes M1+ la
        # consommeront (async with request.app.state.db_sessions() as session).
        engine = db.create_engine(settings)
        app.state.db_sessions = db.create_session_factory(engine)
        yield
        await engine.dispose()

    app = FastAPI(
        title="Orphée API",
        version="0.1.0",
        lifespan=lifespan,
        docs_url=f"{API_PREFIX}/docs",
        openapi_url=f"{API_PREFIX}/openapi.json",
    )
    install_observability(app)

    @app.get("/health", include_in_schema=False)
    def health() -> dict[str, str]:
        return {"status": "ok", "service": "orphee-api"}

    api = APIRouter(prefix=API_PREFIX)
    api.include_router(auth.router)
    api.include_router(ingest.router)
    api.include_router(instruments.router)
    app.include_router(api)
    return app


def app_factory() -> FastAPI:
    """Point d'entrée uvicorn : `uvicorn app.main:app_factory --factory`."""
    return create_app()
