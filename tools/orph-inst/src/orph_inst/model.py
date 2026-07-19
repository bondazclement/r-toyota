"""Modèle pydantic du format `.orphinst` (SPEC §7.1).

L'enveloppe d'édition est du TOML (`instrument.orphinst.toml` + dossier
`samples/`) ; le miroir binaire est `contracts/schemas/instrument.fbs`.
Temps en secondes côté TOML (lisible), en millisecondes entières côté binaire.
"""

from __future__ import annotations

import re
import tomllib
from pathlib import Path
from typing import Annotated, Any, Literal

import tomli_w
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

MidiKey = Annotated[int, Field(ge=0, le=127)]
MidiVelocity = Annotated[int, Field(ge=0, le=127)]

_ID_PATTERN = re.compile(r"^[a-z0-9][a-z0-9-]*(\.[a-z0-9][a-z0-9-]*)+$")

EngineKind = Literal["sampler", "wavetable", "physical", "fm"]
LoopModeName = Literal["off", "forward", "ping_pong"]
SampleFormatName = Literal["pcm_f32", "pcm_s16", "pcm_s24"]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Loop(_Strict):
    start: int = Field(default=0, ge=0)
    end: int = Field(default=0, ge=0)
    mode: LoopModeName = "off"

    @model_validator(mode="after")
    def _check_bounds(self) -> Loop:
        if self.mode != "off" and self.end <= self.start:
            raise ValueError("boucle active mais end <= start")
        return self


class Zone(_Strict):
    key_range: tuple[MidiKey, MidiKey]
    root_key: MidiKey
    sample: str
    loop: Loop = Field(default_factory=Loop)
    fine_tune_cents: int = Field(default=0, ge=-1200, le=1200)
    gain_centi_db: int = Field(default=0, ge=-6000, le=1200)

    @field_validator("sample")
    @classmethod
    def _relative_sample(cls, value: str) -> str:
        path = Path(value)
        if path.is_absolute() or ".." in path.parts:
            raise ValueError(f"chemin d'échantillon non relatif au paquet : {value!r}")
        return value

    @model_validator(mode="after")
    def _check_range(self) -> Zone:
        lo, hi = self.key_range
        if lo > hi:
            raise ValueError(f"key_range inversé : {self.key_range}")
        return self


class Layer(_Strict):
    velocity_range: tuple[MidiVelocity, MidiVelocity] = (0, 127)
    round_robin: int = Field(default=1, ge=1, le=255)
    zones: list[Zone] = Field(min_length=1)

    @model_validator(mode="after")
    def _check_range(self) -> Layer:
        lo, hi = self.velocity_range
        if lo > hi:
            raise ValueError(f"velocity_range inversé : {self.velocity_range}")
        return self


class Envelope(_Strict):
    attack: float = Field(default=0.001, ge=0.0, le=60.0)
    decay: float = Field(default=0.1, ge=0.0, le=60.0)
    sustain: float = Field(default=1.0, ge=0.0, le=1.0)
    release: float = Field(default=0.1, ge=0.0, le=60.0)

    @model_validator(mode="after")
    def _quantize(self) -> Envelope:
        # Le binaire stocke ms entières et sustain Q15 : on quantifie dès la
        # validation pour que decompile(compile(x)) == x au niveau du modèle.
        self.attack = round(self.attack * 1000.0) / 1000.0
        self.decay = round(self.decay * 1000.0) / 1000.0
        self.release = round(self.release * 1000.0) / 1000.0
        self.sustain = round(self.sustain * 32767) / 32767
        return self


class Profile(_Strict):
    max_layers: int = Field(ge=1, le=255)
    sample_rate: int = Field(ge=8000, le=192000)
    sample_format: SampleFormatName = "pcm_s16"
    round_robin: bool = False


class InstrumentMeta(_Strict):
    id: str
    name: str
    family: str  # taxonomie pointée : "keyboard.piano.grand"
    license: str  # SPDX ou nom de la licence de la bibliothèque source
    engine: EngineKind = "sampler"

    @field_validator("id")
    @classmethod
    def _check_id(cls, value: str) -> str:
        if not _ID_PATTERN.match(value):
            raise ValueError(
                f"id invalide : {value!r} (attendu : segments pointés minuscules, "
                "ex. 'orphee.piano.salamander-v3')"
            )
        return value

    @field_validator("name", "family", "license")
    @classmethod
    def _non_empty(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("champ vide")
        return value


class Orphinst(_Strict):
    """Un instrument complet — miroir 1:1 du TOML SPEC §7.1."""

    instrument: InstrumentMeta
    layers: list[Layer] = Field(min_length=1)
    envelope: Envelope = Field(default_factory=Envelope)
    profiles: dict[str, Profile] = Field(default_factory=dict)

    def to_toml_dict(self) -> dict[str, Any]:
        """Représentation TOML canonique (clés ordonnées, défauts inclus)."""
        return self.model_dump(mode="json")

    def to_toml_bytes(self) -> bytes:
        return tomli_w.dumps(self.to_toml_dict()).encode()

    @classmethod
    def from_toml_bytes(cls, raw: bytes) -> Orphinst:
        return cls.model_validate(tomllib.loads(raw.decode()))

    @classmethod
    def load(cls, package_dir: Path) -> Orphinst:
        """Charge `instrument.orphinst.toml` depuis un paquet d'instrument."""
        return cls.from_toml_bytes((package_dir / "instrument.orphinst.toml").read_bytes())

    def validate_samples(self, package_dir: Path) -> list[str]:
        """Chemins d'échantillons manquants (vide = paquet complet)."""
        missing: list[str] = []
        for layer in self.layers:
            for zone in layer.zones:
                if not (package_dir / zone.sample).is_file():
                    missing.append(zone.sample)
        return sorted(set(missing))
