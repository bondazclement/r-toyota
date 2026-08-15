"""Configuration par variables d'environnement (SPEC §10) — préfixe ORPHEE_."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="ORPHEE_", env_file=".env", extra="ignore")

    env: Literal["dev", "test", "prod"] = "dev"
    log_json: bool = True

    database_url: str = "postgresql+asyncpg://orphee:orphee@localhost:5432/orphee"
    redis_url: str = "redis://localhost:6379/0"

    # Secret de signature des jetons — obligatoire hors dev (voir .env.example).
    secret_key: SecretStr = SecretStr("")
    access_token_ttl_seconds: int = Field(default=900, gt=0)
    session_ttl_seconds: int = Field(default=14 * 86400, gt=0)
    cookie_secure: bool = True

    # Utilisateur amorcé par l'environnement (M0-5.3) ; les comptes en base
    # arrivent avec l'usage réel (modèle multi-utilisateur déjà en place).
    bootstrap_user_email: str = ""
    bootstrap_user_password: SecretStr = SecretStr("")

    # Poste local (SPEC §2 : la web app n'est qu'un hôte) : quand `ui_dist`
    # pointe vers le build React, l'API sert aussi l'interface — une seule URL
    # http://localhost:PORT, sans reverse proxy ni second processus.
    ui_dist: str = ""

    # --- Ingestion M1 ---
    blob_root: str = "./data/blobs"
    queue: Literal["sync", "rq"] = "sync"
    separator: Literal["bandsplit", "demucs"] = "bandsplit"
    separator_quality: bool = False
    max_upload_mb: int = Field(default=200, gt=0)
    max_audio_duration_s: int = Field(default=900, gt=0)
    signed_url_ttl_seconds: int = Field(default=3600, gt=0)
    # Rate limiting (SPEC §11) : fenêtre glissante par IP sur upload/analyse.
    rate_limit_uploads_per_minute: int = Field(default=12, gt=0)

    def require_secret(self) -> str:
        secret = self.secret_key.get_secret_value()
        if not secret:
            raise RuntimeError("ORPHEE_SECRET_KEY manquant (voir .env.example)")
        return secret


@lru_cache
def get_settings() -> Settings:
    return Settings()
