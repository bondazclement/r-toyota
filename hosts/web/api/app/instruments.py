"""API du gestionnaire d'instruments (SPEC §7.4) + appariements (§4.8).

    GET  /instruments?family=&q=&license=
    GET  /instruments/{id}
    GET  /instruments/{id}/preview.mp3?pitch=60&velocity=100
    POST /instruments/import            (.sf2 ou .zip SFZ/échantillons)
    POST /instruments/{id}/reindex
    POST /instruments/search-by-audio   (extrait audio → top-N similaires)
    GET  /tracks/{id}/matches           (top-10 par piste, avec explications)

La bibliothèque est globale (pas par utilisateur) mais l'accès requiert une
session ; les pré-écoutes mp3 sont rendues à la demande et mises en cache.
"""

from __future__ import annotations

import asyncio
import tempfile
import uuid
import zipfile
from pathlib import Path
from typing import Annotated, Any

import structlog
from fastapi import APIRouter, Depends, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app import models
from app.auth import CurrentUser, current_user
from app.config import Settings, get_settings
from app.instrument_index import (
    index_instrument,
    refresh_corpus_stats,
    register_instrument,
    source_ref_of,
)

log = structlog.get_logger("orphee.instruments")

router = APIRouter(tags=["instruments"])

PREVIEW_PITCH_DEFAULT = 60
PREVIEW_VELOCITY_DEFAULT = 100
MATCH_TOP_N = 10
CANDIDATE_POOL = 30
IMPORT_MAX_MB = 300


def _sessions(request: Request) -> async_sessionmaker[AsyncSession]:
    return request.app.state.db_sessions  # type: ignore[no-any-return]


# --- Schémas ---------------------------------------------------------------


class InstrumentOut(BaseModel):
    id: str  # instrument_id public (« fluidr3-gm.yamaha-grand-piano »)
    name: str
    family: str
    license: str
    library: str
    engine: str
    indexed: bool
    preview_url: str


class InstrumentDetailOut(InstrumentOut):
    source_kind: str
    render_count: int


class MatchOut(BaseModel):
    instrument_id: str
    name: str
    library: str
    family: str
    license: str
    score: float
    embedding_cosine: float
    descriptor_similarity: float
    explanation: list[str]
    preview_url: str


class StemMatchesOut(BaseModel):
    stem: str
    matches: list[MatchOut]


class ImportResultOut(BaseModel):
    imported: list[InstrumentOut]
    warnings: list[str]


def _preview_url(instrument_id: str, pitch: int = PREVIEW_PITCH_DEFAULT) -> str:
    return (
        f"/api/v1/instruments/{instrument_id}/preview.mp3"
        f"?pitch={pitch}&velocity={PREVIEW_VELOCITY_DEFAULT}"
    )


def _instrument_out(row: models.Instrument) -> InstrumentOut:
    return InstrumentOut(
        id=row.instrument_id,
        name=row.name,
        family=row.family,
        license=row.license,
        library=row.library,
        engine=row.engine,
        indexed=row.indexed_at is not None,
        preview_url=_preview_url(row.instrument_id),
    )


async def _instrument_or_404(session: AsyncSession, instrument_id: str) -> models.Instrument:
    row = await session.scalar(
        select(models.Instrument).where(models.Instrument.instrument_id == instrument_id)
    )
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "instrument inconnu")
    return row


# --- Bibliothèque ----------------------------------------------------------


@router.get("/instruments")
async def list_instruments(
    request: Request,
    user: Annotated[CurrentUser, Depends(current_user)],
    family: str = "",
    q: str = "",
    license: str = "",  # noqa: A002 — nom d'API imposé par la SPEC §7.4
    limit: int = Query(default=200, ge=1, le=500),
) -> list[InstrumentOut]:
    """Liste filtrée : famille par préfixe pointé, q sur le nom, licence."""
    stmt = select(models.Instrument).order_by(models.Instrument.instrument_id).limit(limit)
    if family:
        stmt = stmt.where(models.Instrument.family.startswith(family))
    if q:
        stmt = stmt.where(models.Instrument.name.ilike(f"%{q}%"))
    if license:
        stmt = stmt.where(models.Instrument.license.ilike(f"%{license}%"))
    async with _sessions(request)() as session:
        rows = (await session.scalars(stmt)).all()
    return [_instrument_out(row) for row in rows]


@router.get("/instruments/{instrument_id}")
async def instrument_detail(
    instrument_id: str,
    request: Request,
    user: Annotated[CurrentUser, Depends(current_user)],
) -> InstrumentDetailOut:
    from sqlalchemy import func

    async with _sessions(request)() as session:
        row = await _instrument_or_404(session, instrument_id)
        render_count = (
            await session.scalar(
                select(func.count(models.InstrumentRender.id)).where(
                    models.InstrumentRender.instrument_pk == row.id
                )
            )
            or 0
        )
    base = _instrument_out(row)
    return InstrumentDetailOut(
        **base.model_dump(), source_kind=row.source_kind, render_count=int(render_count)
    )


@router.get("/instruments/{instrument_id}/preview.mp3")
async def instrument_preview(
    instrument_id: str,
    request: Request,
    user: Annotated[CurrentUser, Depends(current_user)],
    settings: Annotated[Settings, Depends(get_settings)],
    pitch: int = Query(default=PREVIEW_PITCH_DEFAULT, ge=0, le=127),
    velocity: int = Query(default=PREVIEW_VELOCITY_DEFAULT, ge=1, le=127),
) -> FileResponse:
    """Pré-écoute d'une note, rendue à la demande puis mise en cache disque."""
    async with _sessions(request)() as session:
        row = await _instrument_or_404(session, instrument_id)
        source = source_ref_of(row)

    cache_dir = Path(settings.blob_root) / "previews"
    cache_dir.mkdir(parents=True, exist_ok=True)
    target = cache_dir / f"{row.instrument_id}-{pitch}-{velocity}.mp3"
    if not target.is_file():
        await asyncio.to_thread(_render_preview, source, pitch, velocity, target)
    return FileResponse(target, media_type="audio/mpeg")


def _render_preview(source: Any, pitch: int, velocity: int, target: Path) -> None:
    import subprocess

    import soundfile
    from orphee_instruments.render import make_renderer

    renderer = make_renderer(source)
    note = renderer.render_note(source, pitch, velocity)
    with tempfile.TemporaryDirectory(prefix="orphee-preview-") as tmp:
        wav_path = Path(tmp) / "note.wav"
        soundfile.write(wav_path, note.audio, note.sample_rate, subtype="PCM_16")
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-i",
                str(wav_path),
                "-codec:a",
                "libmp3lame",
                "-b:a",
                "160k",
                str(target),
            ],
            check=True,
            capture_output=True,
            timeout=60,
        )


@router.post("/instruments/import", status_code=status.HTTP_201_CREATED)
async def import_instruments(
    request: Request,
    user: Annotated[CurrentUser, Depends(current_user)],
    settings: Annotated[Settings, Depends(get_settings)],
    file: UploadFile,
    license: str = Query(default=""),  # noqa: A002
    family: str = Query(default="other"),
    name: str = Query(default=""),
) -> ImportResultOut:
    """Import d'une bibliothèque : .sf2 (presets GM) ou .zip (SFZ/échantillons).

    La licence est **obligatoire** (SPEC §12 : vérifiée et stockée).
    """
    if not license.strip():
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "licence obligatoire")
    filename = (file.filename or "import").lower()
    raw = await file.read()
    if len(raw) > IMPORT_MAX_MB * 1_000_000:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, "archive trop volumineuse")

    from orphee_instruments.taxonomy import slugify

    packages_root = Path(settings.blob_root) / "instrument-packages"
    packages_root.mkdir(parents=True, exist_ok=True)
    slug = slugify(name or Path(filename).stem)

    if filename.endswith(".sf2"):
        target = packages_root / f"{slug}.sf2"
        target.write_bytes(raw)
        imported, warnings = await _register_sf2(request, target, license, slug)
    elif filename.endswith(".zip"):
        package_dir = packages_root / slug
        imported, warnings = await _register_zip(
            request, raw, package_dir, license, family, name or slug, slug
        )
    else:
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, "formats acceptés : .sf2, .zip")
    log.info("instruments_imported", count=len(imported), source=filename, user=user.email)
    return ImportResultOut(imported=imported, warnings=warnings)


async def _register_sf2(
    request: Request, sf2_path: Path, license_name: str, slug: str
) -> tuple[list[InstrumentOut], list[str]]:
    from orphee_instruments.importers.sf2 import list_presets
    from orphee_instruments.library import LibraryInstrument, SourceRef
    from orphee_instruments.taxonomy import slugify

    presets = await asyncio.to_thread(list_presets, sf2_path)
    sessions = _sessions(request)
    imported: list[InstrumentOut] = []
    for preset in presets:
        item = LibraryInstrument(
            instrument_id=f"{slug}.{slugify(preset.name)}",
            name=preset.name,
            family=preset.family,
            license=license_name,
            library=slug,
            source=SourceRef(
                kind="sf2", path=str(sf2_path), bank=preset.bank, program=preset.program
            ),
        )
        await register_instrument(sessions, item)
        async with sessions() as session:
            row = await _instrument_or_404(session, item.instrument_id)
        imported.append(_instrument_out(row))
    return imported, []


async def _register_zip(
    request: Request,
    raw: bytes,
    package_dir: Path,
    license_name: str,
    family: str,
    name: str,
    slug: str,
) -> tuple[list[InstrumentOut], list[str]]:
    import io

    from orphee_instruments.importers.folder import import_folder
    from orphee_instruments.importers.sfz import import_sfz
    from orphee_instruments.library import LibraryInstrument, SourceRef

    package_dir.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        for info in archive.infolist():
            target = package_dir / info.filename
            if not target.resolve().is_relative_to(package_dir.resolve()):
                raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "archive invalide")
        archive.extractall(package_dir)

    warnings: list[str] = []
    sfz_files = sorted(package_dir.rglob("*.sfz"))
    instrument_id = f"import.{slug}"

    def _convert() -> tuple[Any, list[str]]:
        if sfz_files:
            sfz_path = sfz_files[0]
            model = import_sfz(sfz_path, instrument_id, name, family, license_name)
            (sfz_path.parent / "instrument.orphinst.toml").write_bytes(model.to_toml_bytes())
            missing = model.validate_samples(sfz_path.parent)
            return (
                (model, sfz_path.parent),
                [f"échantillon manquant : {m}" for m in missing],
            )
        result = import_folder(package_dir, instrument_id, name, family, license_name)
        return (result.model, package_dir), [f"non mappé : {f}" for f in result.unpitched]

    try:
        (model, root), warnings = await asyncio.to_thread(_convert)
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc)) from exc

    item = LibraryInstrument(
        instrument_id=model.instrument.id,
        name=model.instrument.name,
        family=model.instrument.family,
        license=license_name,
        library=slug,
        source=SourceRef(kind="orphinst", path=str(root)),
    )
    sessions = _sessions(request)
    await register_instrument(sessions, item)
    async with sessions() as session:
        row = await _instrument_or_404(session, item.instrument_id)
    return [_instrument_out(row)], warnings


@router.post("/instruments/{instrument_id}/reindex")
async def reindex_instrument(
    instrument_id: str,
    request: Request,
    user: Annotated[CurrentUser, Depends(current_user)],
) -> dict[str, int]:
    sessions = _sessions(request)
    async with sessions() as session:
        row = await _instrument_or_404(session, instrument_id)
    points = await index_instrument(sessions, row.id)
    samples = await refresh_corpus_stats(sessions)
    return {"fingerprints": points, "corpus_samples": samples}


# --- Appariement (SPEC §4.8) ------------------------------------------------


@router.post("/instruments/search-by-audio")
async def search_by_audio(
    request: Request,
    user: Annotated[CurrentUser, Depends(current_user)],
    file: UploadFile,
    top: int = Query(default=MATCH_TOP_N, ge=1, le=50),
) -> list[MatchOut]:
    """Upload d'un extrait audio → top-N instruments similaires."""
    raw = await file.read()
    if len(raw) > 50_000_000:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, "extrait trop volumineux")

    def _fingerprint() -> tuple[list[float], list[float]]:
        with tempfile.NamedTemporaryFile(suffix=Path(file.filename or "x.wav").suffix) as tmp:
            tmp.write(raw)
            tmp.flush()
            return _fingerprint_audio(Path(tmp.name))

    try:
        embedding, descriptors = await asyncio.to_thread(_fingerprint)
    except Exception as exc:  # noqa: BLE001 — décodage : erreur utilisateur
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY, f"audio illisible : {exc}"
        ) from exc
    return await _match(request, embedding, descriptors, pitches=[], top=top)


def _fingerprint_audio(path: Path, max_seconds: float = 30.0) -> tuple[list[float], list[float]]:
    import librosa
    from orphee_instruments.descriptors import compute_descriptors
    from orphee_instruments.embedding import make_embedding_model

    y, sr = librosa.load(path, sr=22050, mono=True, duration=max_seconds)
    embedding = make_embedding_model().embed(y, int(sr))
    descriptors = compute_descriptors(y, int(sr))
    return [float(v) for v in embedding], [float(v) for v in descriptors]


async def _match(
    request: Request,
    embedding: list[float],
    descriptors: list[float],
    pitches: list[int],
    top: int = MATCH_TOP_N,
) -> list[MatchOut]:
    """k-NN centroïdes (pgvector) puis re-classement fin + fusion + explication."""
    import numpy as np
    from orphee_instruments.matching import (
        fuse,
        pitch_weighted_cosine,
        zscore,
    )

    async with _sessions(request)() as session:
        stats = await session.scalar(
            select(models.CorpusStats).where(models.CorpusStats.name == "default")
        )
        if stats is None:
            raise HTTPException(
                status.HTTP_503_SERVICE_UNAVAILABLE,
                "bibliothèque non indexée (lancer app.bootstrap_instruments --index)",
            )
        candidates = (
            await session.scalars(
                select(models.Instrument)
                .where(models.Instrument.embedding_centroid.is_not(None))
                .order_by(models.Instrument.embedding_centroid.cosine_distance(embedding))
                .limit(CANDIDATE_POOL)
            )
        ).all()
        if not candidates:
            return []
        by_pk = {row.id: row for row in candidates}
        render_rows = (
            await session.execute(
                select(
                    models.InstrumentRender.instrument_pk,
                    models.InstrumentRender.pitch,
                    models.Fingerprint.embedding,
                )
                .join(
                    models.Fingerprint,
                    models.Fingerprint.render_id == models.InstrumentRender.id,
                )
                .where(models.InstrumentRender.instrument_pk.in_(by_pk))
            )
        ).all()

    mean = np.asarray(stats.descriptor_mean, dtype=np.float64)
    std = np.asarray(stats.descriptor_std, dtype=np.float64)
    z_track = zscore(np.asarray(descriptors, dtype=np.float64), mean, std)
    track_embedding = np.asarray(embedding, dtype=np.float64)

    renders_by_pk: dict[uuid.UUID, list[tuple[int, Any]]] = {}
    for instrument_pk, pitch, fp_embedding in render_rows:
        renders_by_pk.setdefault(instrument_pk, []).append(
            (int(pitch), np.asarray(fp_embedding, dtype=np.float64))
        )

    matches: list[MatchOut] = []
    for row in candidates:
        cosine = pitch_weighted_cosine(track_embedding, renders_by_pk.get(row.id, []), pitches)
        z_instr = zscore(np.asarray(row.descriptor_centroid, dtype=np.float64), mean, std)
        fused = fuse(cosine, z_track, z_instr)
        matches.append(
            MatchOut(
                instrument_id=row.instrument_id,
                name=row.name,
                library=row.library,
                family=row.family,
                license=row.license,
                score=round(fused.score, 4),
                embedding_cosine=round(fused.embedding_cosine, 4),
                descriptor_similarity=round(fused.descriptor_similarity, 4),
                explanation=fused.explanation,
                preview_url=_preview_url(
                    row.instrument_id,
                    pitch=int(np.median(pitches)) if pitches else PREVIEW_PITCH_DEFAULT,
                ),
            )
        )
    matches.sort(key=lambda m: m.score, reverse=True)
    return matches[:top]


@router.get("/tracks/{track_id}/matches")
async def track_matches(
    track_id: uuid.UUID,
    request: Request,
    user: Annotated[CurrentUser, Depends(current_user)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> list[StemMatchesOut]:
    """Top-10 d'instruments par stem présent, avec justification (SPEC §4.8)."""
    import json

    from orphee_common.blobstore import FsBlobStore

    from app.ingest import _owned_track

    async with _sessions(request)() as session:
        track = await _owned_track(session, track_id, user)
        stems = (
            await session.scalars(
                select(models.Stem).where(
                    models.Stem.track_id == track.id, models.Stem.present.is_(True)
                )
            )
        ).all()
        score = await session.scalar(select(models.Score).where(models.Score.track_id == track.id))
    if not stems:
        return []

    blobs = FsBlobStore(Path(settings.blob_root))
    pitches_by_stem: dict[str, list[int]] = {}
    if score is not None:
        with blobs.open(score.json_hash) as handle:
            summary = json.load(handle)
        for track_json in summary.get("tracks", []):
            pitches_by_stem[track_json["stem"]] = [
                int(note["pitch"]) for note in track_json.get("notes", [])
            ]

    results: list[StemMatchesOut] = []
    for stem in stems:
        embedding, descriptors = await asyncio.to_thread(
            _fingerprint_audio, blobs.path_of(stem.blob_hash)
        )
        matches = await _match(request, embedding, descriptors, pitches_by_stem.get(stem.kind, []))
        results.append(StemMatchesOut(stem=stem.kind, matches=matches))
    return results
