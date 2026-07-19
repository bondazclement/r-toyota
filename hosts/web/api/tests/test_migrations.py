"""Vérifie la migration initiale en mode offline (--sql), sans base réelle."""

import io
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config

API_DIR = Path(__file__).resolve().parents[1]


def test_initial_migration_sql(test_env: None, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ORPHEE_DATABASE_URL", "postgresql+asyncpg://orphee:orphee@db:5432/orphee")
    from app.config import get_settings

    get_settings.cache_clear()

    buffer = io.StringIO()
    config = Config(str(API_DIR / "alembic.ini"), output_buffer=buffer, stdout=buffer)
    command.upgrade(config, "head", sql=True)
    sql = buffer.getvalue()

    for fragment in (
        "CREATE TABLE users",
        "CREATE TABLE projects",
        "CREATE TABLE tracks",
        "CREATE UNIQUE INDEX ix_users_email",
        "FOREIGN KEY(owner_id) REFERENCES users (id) ON DELETE CASCADE",
    ):
        assert fragment in sql, f"fragment absent du SQL généré : {fragment}"
