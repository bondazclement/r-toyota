"""Modèle de données — multi-utilisateur dès l'origine (SPEC §11)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    BigInteger,
    DateTime,
    ForeignKey,
    SmallInteger,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base

# Dimensions des empreintes (SPEC §4.8) — doivent matcher la migration 0004.
EMBEDDING_DIM = 512
DESCRIPTOR_DIM = 112


def _uuid() -> uuid.UUID:
    return uuid.uuid4()


class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=_uuid)
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    display_name: Mapped[str] = mapped_column(String(120), default="")
    is_admin: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), default=lambda: datetime.now(UTC)
    )

    projects: Mapped[list[Project]] = relationship(back_populates="owner")


class Project(Base):
    __tablename__ = "projects"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=_uuid)
    owner_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), default=lambda: datetime.now(UTC)
    )

    owner: Mapped[User] = relationship(back_populates="projects")
    tracks: Mapped[list[Track]] = relationship(back_populates="project")


class Track(Base):
    """Un morceau uploadé dans un projet (l'audio vit dans le BlobStore)."""

    __tablename__ = "tracks"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=_uuid)
    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), index=True
    )
    title: Mapped[str] = mapped_column(String(300), default="")
    original_filename: Mapped[str] = mapped_column(String(300), default="")
    source_hash: Mapped[str] = mapped_column(String(64), default="")
    status: Mapped[str] = mapped_column(String(32), default="new")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), default=lambda: datetime.now(UTC)
    )

    project: Mapped[Project] = relationship(back_populates="tracks")
    asset: Mapped[AudioAsset | None] = relationship(back_populates="track")
    stems: Mapped[list[Stem]] = relationship(back_populates="track")
    jobs: Mapped[list[Job]] = relationship(back_populates="track")


class AudioAsset(Base):
    """Résultat du décodage (miroir DB de `orphee.AudioAsset`, audio.fbs)."""

    __tablename__ = "audio_assets"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=_uuid)
    track_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tracks.id", ondelete="CASCADE"), unique=True
    )
    blob_hash: Mapped[str] = mapped_column(String(64))
    pcm_hash: Mapped[str] = mapped_column(String(64), index=True)
    codec: Mapped[str] = mapped_column(String(60), default="")
    container: Mapped[str] = mapped_column(String(120), default="")
    duration_us: Mapped[int] = mapped_column(BigInteger, default=0)
    sample_rate: Mapped[int] = mapped_column(default=0)
    channels: Mapped[int] = mapped_column(SmallInteger, default=0)
    source_channels: Mapped[int] = mapped_column(SmallInteger, default=0)
    lufs_centi: Mapped[int | None] = mapped_column(SmallInteger, default=None)
    title: Mapped[str] = mapped_column(String(300), default="")
    artist: Mapped[str] = mapped_column(String(300), default="")

    track: Mapped[Track] = relationship(back_populates="asset")


class Stem(Base):
    """Un stem séparé (miroir DB de `orphee.Stem`, audio.fbs)."""

    __tablename__ = "stems"
    __table_args__ = (UniqueConstraint("track_id", "kind", name="uq_stems_track_kind"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=_uuid)
    track_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tracks.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[str] = mapped_column(String(16))
    blob_hash: Mapped[str] = mapped_column(String(64))
    present: Mapped[bool] = mapped_column(default=True)
    rms_centi_dbfs: Mapped[int] = mapped_column(default=0)
    separator: Mapped[str] = mapped_column(String(60), default="")
    cache_key: Mapped[str] = mapped_column(String(200), default="", index=True)

    track: Mapped[Track] = relationship(back_populates="stems")


class Job(Base):
    """Suivi d'analyse (miroir DB de `orphee.Job`, job.fbs)."""

    __tablename__ = "jobs"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=_uuid)
    track_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tracks.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[str] = mapped_column(String(32), default="analyze")
    state: Mapped[str] = mapped_column(String(16), default="pending")
    error: Mapped[str] = mapped_column(String(500), default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), default=lambda: datetime.now(UTC)
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
    )

    track: Mapped[Track] = relationship(back_populates="jobs")
    steps: Mapped[list[JobStep]] = relationship(back_populates="job", order_by="JobStep.position")


class JobStep(Base):
    __tablename__ = "job_steps"
    __table_args__ = (UniqueConstraint("job_id", "name", name="uq_job_steps_job_name"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=_uuid)
    job_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), index=True)
    position: Mapped[int] = mapped_column(SmallInteger, default=0)
    name: Mapped[str] = mapped_column(String(32))
    state: Mapped[str] = mapped_column(String(16), default="pending")
    progress_permille: Mapped[int] = mapped_column(SmallInteger, default=0)
    message: Mapped[str] = mapped_column(String(500), default="")
    cache_key: Mapped[str] = mapped_column(String(200), default="")
    cached: Mapped[bool] = mapped_column(default=False)

    job: Mapped[Job] = relationship(back_populates="steps")


class Score(Base):
    """Partition produite par l'analyse (blobs .orph / MusicXML / MIDI / JSON)."""

    __tablename__ = "scores"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=_uuid)
    track_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tracks.id", ondelete="CASCADE"), unique=True
    )
    orph_hash: Mapped[str] = mapped_column(String(64))
    musicxml_hash: Mapped[str] = mapped_column(String(64))
    midi_hash: Mapped[str] = mapped_column(String(64))
    json_hash: Mapped[str] = mapped_column(String(64))
    tempo_bpm: Mapped[float] = mapped_column()
    note_count: Mapped[int] = mapped_column(default=0)
    generator: Mapped[str] = mapped_column(String(60), default="")


class Instrument(Base):
    """Instrument de la bibliothèque (SPEC §7) + centroïdes d'empreinte (§4.8)."""

    __tablename__ = "instruments"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=_uuid)
    instrument_id: Mapped[str] = mapped_column(String(200), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(300))
    family: Mapped[str] = mapped_column(String(120), index=True)
    license: Mapped[str] = mapped_column(String(120))
    library: Mapped[str] = mapped_column(String(120), index=True)
    engine: Mapped[str] = mapped_column(String(20), default="sampler")
    source_kind: Mapped[str] = mapped_column(String(16))  # sf2 | orphinst
    source_path: Mapped[str] = mapped_column(String(500))
    source_bank: Mapped[int] = mapped_column(SmallInteger, default=0)
    source_program: Mapped[int] = mapped_column(SmallInteger, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), default=lambda: datetime.now(UTC)
    )
    indexed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    # Centroïdes sur les rendus de la grille (k-NN grossier, SPEC §4.8).
    embedding_centroid: Mapped[Any | None] = mapped_column(Vector(EMBEDDING_DIM), default=None)
    descriptor_centroid: Mapped[Any | None] = mapped_column(Vector(DESCRIPTOR_DIM), default=None)

    renders: Mapped[list[InstrumentRender]] = relationship(back_populates="instrument")


class InstrumentRender(Base):
    """Un point de la grille de rendu hors-ligne (SPEC §7.3)."""

    __tablename__ = "instrument_renders"
    __table_args__ = (
        UniqueConstraint("instrument_pk", "pitch", "dynamic", name="uq_renders_point"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=_uuid)
    instrument_pk: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("instruments.id", ondelete="CASCADE"), index=True
    )
    pitch: Mapped[int] = mapped_column(SmallInteger)
    dynamic: Mapped[str] = mapped_column(String(8))  # pp | mf | ff
    velocity: Mapped[int] = mapped_column(SmallInteger)
    renderer: Mapped[str] = mapped_column(String(60), default="")

    instrument: Mapped[Instrument] = relationship(back_populates="renders")
    fingerprint: Mapped[Fingerprint | None] = relationship(back_populates="render")


class Fingerprint(Base):
    """Empreinte d'un rendu : embedding (étage B) + descripteurs (étage A)."""

    __tablename__ = "fingerprints"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=_uuid)
    render_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("instrument_renders.id", ondelete="CASCADE"), unique=True
    )
    embedding_model: Mapped[str] = mapped_column(String(60), default="")
    embedding: Mapped[Any] = mapped_column(Vector(EMBEDDING_DIM))
    descriptors: Mapped[Any] = mapped_column(Vector(DESCRIPTOR_DIM))

    render: Mapped[InstrumentRender] = relationship(back_populates="fingerprint")


class CorpusStats(Base):
    """Moyenne/écart-type des descripteurs sur le corpus (z-score, SPEC §4.8)."""

    __tablename__ = "corpus_stats"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=_uuid)
    name: Mapped[str] = mapped_column(String(60), unique=True, default="default")
    sample_count: Mapped[int] = mapped_column(default=0)
    descriptor_mean: Mapped[Any] = mapped_column(Vector(DESCRIPTOR_DIM))
    descriptor_std: Mapped[Any] = mapped_column(Vector(DESCRIPTOR_DIM))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
    )
