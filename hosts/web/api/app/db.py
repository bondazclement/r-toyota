"""Accès base de données : SQLAlchemy 2 async + PostgreSQL (SPEC §3.3).

La factory de sessions est posée dans `app.state.db_sessions` par le lifespan
(main.py) ; les routes qui en ont besoin (M1+) la lisent depuis la requête.
"""

from __future__ import annotations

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
    # Les colonnes pgvector passent par le type SQLAlchemy `pgvector.sqlalchemy
    # .Vector` (encodage/décodage texte) : aucun codec asyncpg à enregistrer —
    # en enregistrer un ferait doublon avec le bind processor et casserait
    # l'insertion (chaîne reçue là où le codec attend une liste).
    return create_async_engine(settings.database_url, pool_pre_ping=True)


def create_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(engine, expire_on_commit=False)
