"""Exécution d'un job d'analyse (M1 : decode → separate).

`run_analysis_job` est une fonction synchrone : elle est exécutée telle quelle
par un worker RQ, ou dans un thread (`run_in_threadpool`) quand la file est
`sync`. Elle ouvre sa propre connexion base (boucle asyncio dédiée) et met à
jour jobs/job_steps au fil des événements de progression du pipeline.
"""

from __future__ import annotations

import asyncio
import uuid
from pathlib import Path

import structlog
from orphee_common.blobstore import FsBlobStore
from orphee_transcribe.pipeline import (
    ANALYSIS_STEP_NAMES,
    AnalysisResult,
    IngestResult,
    ProgressEvent,
    StemRecord,
    run_analysis,
)
from orphee_transcribe.separate import make_separator
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app import models

log = structlog.get_logger("orphee.worker")

ANALYSIS_STEPS = ANALYSIS_STEP_NAMES


def run_analysis_job(
    job_id: str,
    track_id: str,
    database_url: str,
    blob_root: str,
    separator_kind: str,
    separator_quality: bool = False,
    max_audio_duration_s: float = 900.0,
) -> None:
    asyncio.run(
        _run(
            uuid.UUID(job_id),
            uuid.UUID(track_id),
            database_url,
            Path(blob_root),
            separator_kind,
            separator_quality,
            max_audio_duration_s,
        )
    )


async def _run(
    job_id: uuid.UUID,
    track_id: uuid.UUID,
    database_url: str,
    blob_root: Path,
    separator_kind: str,
    separator_quality: bool,
    max_audio_duration_s: float,
) -> None:
    engine = create_async_engine(database_url)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    blobs = FsBlobStore(blob_root)
    separator = make_separator(separator_kind, quality=separator_quality)
    loop = asyncio.get_running_loop()

    async def update_step(event: ProgressEvent) -> None:
        async with sessions() as session:
            step = await session.scalar(
                select(models.JobStep).where(
                    models.JobStep.job_id == job_id, models.JobStep.name == event.step
                )
            )
            if step is not None:
                step.state = event.state
                step.progress_permille = event.progress_permille
                step.message = event.message[:500]
                step.cache_key = event.cache_key[:200]
                step.cached = event.cached
                await session.commit()

    def progress(event: ProgressEvent) -> None:
        # Le pipeline tourne dans un thread sans boucle : on repasse par celle-ci.
        asyncio.run_coroutine_threadsafe(update_step(event), loop).result()

    async def set_job(state: str, error: str = "") -> None:
        async with sessions() as session:
            job = await session.get(models.Job, job_id)
            track = await session.get(models.Track, track_id)
            if job is not None:
                job.state = state
                job.error = error[:500]
            if track is not None:
                track.status = {
                    "running": "analyzing",
                    "succeeded": "ready",
                    "failed": "failed",
                }.get(state, track.status)
            await session.commit()

    async def stem_cache_lookup(cache_key: str) -> list[StemRecord] | None:
        """Stems déjà calculés pour cette clé (peu importe la piste porteuse)."""
        from orphee_transcribe.separate import STEM_KINDS

        async with sessions() as session:
            rows = (
                await session.scalars(select(models.Stem).where(models.Stem.cache_key == cache_key))
            ).all()
        by_kind: dict[str, models.Stem] = {}
        for row in rows:
            by_kind.setdefault(row.kind, row)
        if set(by_kind) != set(STEM_KINDS):
            return None
        return [
            StemRecord(
                kind=kind,
                blob_hash=by_kind[kind].blob_hash,
                present=by_kind[kind].present,
                rms_centi_dbfs=by_kind[kind].rms_centi_dbfs,
            )
            for kind in STEM_KINDS
        ]

    def stem_cache_get(cache_key: str) -> list[StemRecord] | None:
        return asyncio.run_coroutine_threadsafe(stem_cache_lookup(cache_key), loop).result()

    try:
        async with sessions() as session:
            track = await session.get(models.Track, track_id)
            if track is None or not track.source_hash:
                raise RuntimeError(f"piste {track_id} introuvable ou sans source")
            source_hash = track.source_hash

        await set_job("running")
        source_path = blobs.path_of(source_hash)

        result: AnalysisResult = await asyncio.to_thread(
            run_analysis,
            source_path,
            source_hash,
            blobs,
            separator,
            progress,
            stem_cache_get,
            max_audio_duration_s,
        )
        await _persist(sessions, track_id, result.ingest)
        await _persist_score(sessions, track_id, blobs, result)
        await set_job("succeeded")
        log.info("analysis_done", track_id=str(track_id), cached=result.ingest.separate_cached)
    except Exception as exc:  # noqa: BLE001 — l'échec est l'état terminal du job
        await set_job("failed", error=str(exc))
        log.error("analysis_failed", track_id=str(track_id), error=str(exc))
    finally:
        await engine.dispose()


async def _persist(
    sessions: async_sessionmaker[AsyncSession], track_id: uuid.UUID, result: IngestResult
) -> None:
    decoded = result.decoded
    async with sessions() as session:
        await session.execute(
            delete(models.AudioAsset).where(models.AudioAsset.track_id == track_id)
        )
        await session.execute(delete(models.Stem).where(models.Stem.track_id == track_id))
        session.add(
            models.AudioAsset(
                track_id=track_id,
                blob_hash=result.source_hash,
                pcm_hash=result.pcm_hash,
                codec=decoded.probe.codec,
                container=decoded.probe.container[:120],
                duration_us=int(decoded.probe.duration_s * 1_000_000),
                sample_rate=44_100,
                channels=decoded.out_channels,
                source_channels=decoded.probe.channels,
                lufs_centi=decoded.lufs_centi,
                title=decoded.title[:300],
                artist=decoded.artist[:300],
            )
        )
        from orphee_transcribe.pipeline import separate_cache_key

        cache_key = separate_cache_key(
            result.pcm_hash, result.separator_name, result.separator_version
        )
        for stem in result.stems:
            session.add(
                models.Stem(
                    track_id=track_id,
                    kind=stem.kind,
                    blob_hash=stem.blob_hash,
                    present=stem.present,
                    rms_centi_dbfs=stem.rms_centi_dbfs,
                    separator=f"{result.separator_name}/{result.separator_version}",
                    cache_key=cache_key,
                )
            )
        await session.commit()


__all__ = ["ANALYSIS_STEPS", "run_analysis_job"]


async def _persist_score(
    sessions: async_sessionmaker[AsyncSession],
    track_id: uuid.UUID,
    blobs: FsBlobStore,
    result: AnalysisResult,
) -> None:
    score = result.score
    hashes = {
        "orph_hash": blobs.put_bytes(score.orph),
        "musicxml_hash": blobs.put_bytes(score.musicxml),
        "midi_hash": blobs.put_bytes(score.midi),
        "json_hash": blobs.put_bytes(score.json_summary),
    }
    async with sessions() as session:
        await session.execute(delete(models.Score).where(models.Score.track_id == track_id))
        session.add(
            models.Score(
                track_id=track_id,
                tempo_bpm=score.tempo_bpm,
                note_count=score.note_count,
                generator="orphee.transcribe/0.1.0",
                **hashes,
            )
        )
        await session.commit()
