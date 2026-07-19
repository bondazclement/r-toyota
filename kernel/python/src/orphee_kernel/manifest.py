"""Modèle et chargement du manifeste `module.toml` (SPEC §2.1)."""

from __future__ import annotations

import re
import tomllib
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from orphee_kernel.targets import Target

_ID_RE = re.compile(r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_-]*)+$")
_VERSION_RE = re.compile(r"^\d+\.\d+\.\d+([-+][0-9A-Za-z.-]+)?$")
_CAPABILITY_RE = re.compile(r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_-]*)+$")


class ManifestError(Exception):
    """Manifeste absent, illisible ou invalide."""


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class ModuleSection(_StrictModel):
    id: str
    version: str
    runtime: Literal["python", "native", "ts"]
    targets: list[Target] = Field(min_length=1)
    description: str = ""

    @field_validator("id")
    @classmethod
    def _check_id(cls, v: str) -> str:
        if not _ID_RE.match(v):
            raise ValueError(f"id de module invalide : {v!r} (attendu : 'orphee.xxx')")
        return v

    @field_validator("version")
    @classmethod
    def _check_version(cls, v: str) -> str:
        if not _VERSION_RE.match(v):
            raise ValueError(f"version non SemVer : {v!r}")
        return v


class Capabilities(_StrictModel):
    provides: list[str] = []
    requires: list[str] = []

    @field_validator("provides", "requires")
    @classmethod
    def _check_capabilities(cls, v: list[str]) -> list[str]:
        for cap in v:
            if not _CAPABILITY_RE.match(cap):
                raise ValueError(f"capacité invalide : {cap!r} (attendu : 'domaine.nom')")
        return v


class IoPort(_StrictModel):
    name: str
    type: str


class IoSection(_StrictModel):
    inputs: list[IoPort] = []
    outputs: list[IoPort] = []


class Resources(_StrictModel):
    gpu_optional: bool = False
    peak_ram_mb: int | None = Field(default=None, gt=0)


class ModuleManifest(_StrictModel):
    module: ModuleSection
    capabilities: Capabilities = Capabilities()
    io: IoSection = IoSection()
    resources: Resources = Resources()

    @property
    def id(self) -> str:
        return self.module.id

    def supports(self, target: Target) -> bool:
        return target in self.module.targets


def load_manifest(path: Path) -> ModuleManifest:
    """Charge et valide un `module.toml` ; erreurs précises via ManifestError."""
    try:
        raw = tomllib.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ManifestError(f"manifeste introuvable : {path}") from exc
    except tomllib.TOMLDecodeError as exc:
        raise ManifestError(f"TOML invalide dans {path} : {exc}") from exc
    try:
        return ModuleManifest.model_validate(raw)
    except ValidationError as exc:
        raise ManifestError(f"manifeste invalide ({path}) : {exc}") from exc
