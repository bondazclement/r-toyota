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
    _mount_ui(app, settings)
    return app


def _mount_ui(app: FastAPI, settings: Settings) -> None:
    """Sert le build de l'UI depuis l'API (installation locale, SPEC §10).

    Déclaré APRÈS les routes d'API : la route attrape-tout ne peut donc pas
    les masquer, et un chemin `/api/...` inconnu reste un 404 JSON plutôt
    qu'une page HTML.
    """
    from pathlib import Path

    from fastapi import HTTPException
    from fastapi.responses import FileResponse
    from fastapi.staticfiles import StaticFiles

    if not settings.ui_dist:
        return
    dist = Path(settings.ui_dist).expanduser()
    index = dist / "index.html"
    if not index.is_file():
        return
    if (dist / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa(full_path: str) -> FileResponse:
        if full_path.startswith(("api/", "metrics", "health")):
            raise HTTPException(404, "not found")
        candidate = (dist / full_path).resolve()
        if full_path and candidate.is_file() and candidate.is_relative_to(dist.resolve()):
            return FileResponse(candidate)
        # Routes client (react-router) : l'index prend le relais.
        return FileResponse(index)


def app_factory() -> FastAPI:
    """Point d'entrée uvicorn : `uvicorn app.main:app_factory --factory`."""
    return create_app()
