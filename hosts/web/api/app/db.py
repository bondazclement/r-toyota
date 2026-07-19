"""Accès base de données : SQLAlchemy 2 async + PostgreSQL (SPEC §3.3)."""

from __future__ import annotations

from collections.abc import AsyncIterator

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from app.config import Settings


class Base(DeclarativeBase):
    pass


def create_engine(settings: Settings) -> AsyncEngine:
    return create_async_engine(settings.database_url, pool_pre_ping=True)


def create_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(engine, expire_on_commit=False)


def session_dependency() -> AsyncIterator[AsyncSession]:
    """Dépendance FastAPI ; remplacée par l'app au démarrage (voir main.py)."""
    raise NotImplementedError("session factory non initialisée")
