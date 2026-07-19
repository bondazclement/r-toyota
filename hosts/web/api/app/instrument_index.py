"""Indexation des instruments (SPEC §4.8, §7.3) — corpus, rendus, empreintes.

- `sync_corpus` : upsert du corpus d'amorçage FluidR3_GM (M4-1.5) ;
- `index_instrument` : grille de rendus → empreintes (embedding + descripteurs)
  → centroïdes, persistés dans instruments/instrument_renders/fingerprints ;
- `refresh_corpus_stats` : moyenne/écart-type corpus pour le z-score (§4.8).

Tout est async (mêmes sessions que l'API) ; le rendu et le calcul d'empreintes
tournent dans un thread (`asyncio.to_thread`) comme le pipeline d'analyse.

Amorçage complet : `uv run python -m app.bootstrap_instruments --index`.
"""

from __future__ import annotations

import asyncio
import uuid
from datetime import UTC, datetime
from pathlib import Path

import structlog
from orphee_instruments.descriptors import compute_descriptors
from orphee_instruments.embedding import EmbeddingModel, make_embedding_model
from orphee_instruments.library import (
    DEFAULT_SF2,
    LibraryInstrument,
    SourceRef,
    bootstrap_fluid_gm,
)
from orphee_instruments.render import RenderedNote, make_renderer
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app import models

log = structlog.get_logger("orphee.instruments")


def source_ref_of(instrument: models.Instrument) -> SourceRef:
    return SourceRef(
        kind=instrument.source_kind,  # type: ignore[arg-type]
        path=instrument.source_path,
        bank=instrument.source_bank,
        program=instrument.source_program,
    )


async def sync_corpus(
    sessions: async_sessionmaker[AsyncSession],
    sf2_path: Path = DEFAULT_SF2,
    limit: int | None = None,
) -> int:
    """Insère les instruments d'amorçage absents ; renvoie le nombre ajouté."""
    corpus = bootstrap_fluid_gm(sf2_path)
    if limit is not None:
        corpus = corpus[:limit]
    added = 0
    async with sessions() as session:
        existing = set((await session.scalars(select(models.Instrument.instrument_id))).all())
        for item in corpus:
            if item.instrument_id in existing:
                continue
            session.add(_row_of(item))
            added += 1
        await session.commit()
    return added


def _row_of(item: LibraryInstrument) -> models.Instrument:
    return models.Instrument(
        instrument_id=item.instrument_id,
        name=item.name,
        family=item.family,
        license=item.license,
        library=item.library,
        engine="sampler",
        source_kind=item.source.kind,
        source_path=item.source.path,
        source_bank=item.source.bank,
        source_program=item.source.program,
    )


async def register_instrument(
    sessions: async_sessionmaker[AsyncSession], item: LibraryInstrument
) -> uuid.UUID:
    """Enregistre (ou retrouve) un instrument importé ; renvoie sa clé."""
    async with sessions() as session:
        row = await session.scalar(
            select(models.Instrument).where(models.Instrument.instrument_id == item.instrument_id)
        )
        if row is None:
            row = _row_of(item)
            session.add(row)
            await session.commit()
        return row.id


def _fingerprint_note(
    note: RenderedNote, embedding_model: EmbeddingModel
) -> tuple[list[float], list[float]]:
    embedding = embedding_model.embed(note.audio, note.sample_rate)
    descriptors = compute_descriptors(note.audio, note.sample_rate)
    return [float(v) for v in embedding], [float(v) for v in descriptors]


async def index_instrument(
    sessions: async_sessionmaker[AsyncSession],
    instrument_pk: uuid.UUID,
    embedding_model: EmbeddingModel | None = None,
) -> int:
    """(Re)calcule rendus + empreintes + centroïdes ; renvoie le nb de points."""
    import numpy as np

    model = embedding_model or make_embedding_model()
    async with sessions() as session:
        instrument = await session.get(models.Instrument, instrument_pk)
        if instrument is None:
            raise ValueError(f"instrument {instrument_pk} introuvable")
        source = source_ref_of(instrument)
        renderer_label = ""

    def _render_and_fingerprint() -> tuple[
        str, list[tuple[RenderedNote, list[float], list[float]]]
    ]:
        renderer = make_renderer(source)
        notes = renderer.render_grid(source)
        label = f"{renderer.name}/{renderer.version}"
        return label, [(note, *_fingerprint_note(note, model)) for note in notes]

    renderer_label, points = await asyncio.to_thread(_render_and_fingerprint)
    # Les tranches silencieuses (hauteur hors tessiture de l'instrument) sont
    # écartées : elles pollueraient centroïdes et statistiques corpus.
    kept = [
        (note, embedding, descriptors) for note, embedding, descriptors in points if any(embedding)
    ]
    if not kept:
        raise ValueError("aucun rendu exploitable (instrument muet ?)")

    embeddings = np.asarray([e for _, e, _ in kept], dtype=np.float64)
    descriptors = np.asarray([d for _, _, d in kept], dtype=np.float64)
    embedding_centroid = embeddings.mean(axis=0)
    norm = float(np.linalg.norm(embedding_centroid))
    if norm > 0:
        embedding_centroid = embedding_centroid / norm
    descriptor_centroid = descriptors.mean(axis=0)

    async with sessions() as session:
        await session.execute(
            delete(models.InstrumentRender).where(
                models.InstrumentRender.instrument_pk == instrument_pk
            )
        )
        for note, embedding, descriptor_values in kept:
            render = models.InstrumentRender(
                instrument_pk=instrument_pk,
                pitch=note.pitch,
                dynamic=note.dynamic,
                velocity=note.velocity,
                renderer=renderer_label,
            )
            session.add(render)
            await session.flush()
            session.add(
                models.Fingerprint(
                    render_id=render.id,
                    embedding_model=f"{model.name}/{model.version}",
                    embedding=embedding,
                    descriptors=descriptor_values,
                )
            )
        instrument = await session.get(models.Instrument, instrument_pk)
        assert instrument is not None
        instrument.embedding_centroid = [float(v) for v in embedding_centroid]
        instrument.descriptor_centroid = [float(v) for v in descriptor_centroid]
        instrument.indexed_at = datetime.now(UTC)
        await session.commit()
    log.info(
        "instrument_indexed",
        instrument=str(instrument_pk),
        points=len(kept),
        renderer=renderer_label,
    )
    return len(kept)


async def refresh_corpus_stats(sessions: async_sessionmaker[AsyncSession]) -> int:
    """Recalcule moyenne/écart-type des descripteurs sur toutes les empreintes."""
    import numpy as np

    async with sessions() as session:
        rows = (await session.scalars(select(models.Fingerprint.descriptors))).all()
        if not rows:
            return 0
        matrix = np.asarray([np.asarray(row, dtype=np.float64) for row in rows])
        mean = matrix.mean(axis=0)
        std = matrix.std(axis=0)
        stats = await session.scalar(
            select(models.CorpusStats).where(models.CorpusStats.name == "default")
        )
        if stats is None:
            stats = models.CorpusStats(
                name="default",
                sample_count=len(rows),
                descriptor_mean=[float(v) for v in mean],
                descriptor_std=[float(v) for v in std],
            )
            session.add(stats)
        else:
            stats.sample_count = len(rows)
            stats.descriptor_mean = [float(v) for v in mean]
            stats.descriptor_std = [float(v) for v in std]
        await session.commit()
        return len(rows)


async def count_indexed(sessions: async_sessionmaker[AsyncSession]) -> tuple[int, int]:
    async with sessions() as session:
        total = await session.scalar(select(func.count(models.Instrument.id))) or 0
        indexed = (
            await session.scalar(
                select(func.count(models.Instrument.id)).where(
                    models.Instrument.indexed_at.is_not(None)
                )
            )
            or 0
        )
        return int(total), int(indexed)
