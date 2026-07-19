"""Endpoints d'ingestion M1 (SPEC §4.9) : projets, upload, analyse, stems, jobs.

L'upload accepte le multipart (l'ingestion par URL arrive avec un garde
anti-SSRF dédié — voir PLAN M1-5.1). Les stems sont servis via des URLs
signées à expiration sur /api/v1/blobs/{hash}.
"""

from __future__ import annotations

import asyncio
import time
import uuid
from collections.abc import Sequence
from typing import Annotated, Literal

import structlog
from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Request,
    UploadFile,
    WebSocket,
    status,
)
from fastapi.responses import FileResponse
from orphee_common.blobstore import BlobMissingError, FsBlobStore
from orphee_common.signing import make_signature, verify_signature
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from starlette.concurrency import run_in_threadpool

from app import models, worker
from app.auth import CurrentUser, current_user
from app.config import Settings, get_settings
from app.ratelimit import SlidingWindowLimiter, client_ip

log = structlog.get_logger("orphee.ingest")

router = APIRouter(tags=["ingestion"])

ALLOWED_EXTENSIONS = {
    "mp3",
    "m4a",
    "mp4",
    "aac",
    "wav",
    "flac",
    "ogg",
    "opus",
    "wma",
    "aiff",
    "aif",
    "alac",
    "ape",
    "mkv",
    "webm",
    "mov",
}

_upload_limiter: SlidingWindowLimiter | None = None


def _limiter(settings: Settings) -> SlidingWindowLimiter:
    global _upload_limiter  # noqa: PLW0603 — état de processus assumé (mono-instance)
    if _upload_limiter is None or _upload_limiter.limit != settings.rate_limit_uploads_per_minute:
        _upload_limiter = SlidingWindowLimiter(settings.rate_limit_uploads_per_minute)
    return _upload_limiter


def _sessions(request: Request) -> async_sessionmaker[AsyncSession]:
    return request.app.state.db_sessions  # type: ignore[no-any-return]


def _blobs(settings: Settings) -> FsBlobStore:
    from pathlib import Path

    return FsBlobStore(Path(settings.blob_root))


async def _ensure_user(session: AsyncSession, email: str) -> models.User:
    user = await session.scalar(select(models.User).where(models.User.email == email))
    if user is None:
        user = models.User(email=email, password_hash="", display_name=email.split("@")[0])
        session.add(user)
        await session.flush()
    return user


# --- Schémas ---------------------------------------------------------------


class ProjectIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)


class ProjectOut(BaseModel):
    id: uuid.UUID
    name: str
    track_count: int


class TrackOut(BaseModel):
    id: uuid.UUID
    project_id: uuid.UUID
    title: str
    original_filename: str
    status: str


class AssetOut(BaseModel):
    codec: str
    container: str
    duration_us: int
    sample_rate: int
    channels: int
    source_channels: int
    lufs_centi: int | None
    title: str
    artist: str


class StepOut(BaseModel):
    name: str
    state: str
    progress_permille: int
    message: str
    cached: bool


class JobOut(BaseModel):
    id: uuid.UUID
    state: str
    error: str
    steps: list[StepOut]


class StemOut(BaseModel):
    kind: str
    present: bool
    rms_centi_dbfs: int
    separator: str
    url: str


class ChordIn(BaseModel):
    start_tick: int = Field(ge=0)
    end_tick: int = Field(gt=0)
    root: int = Field(ge=0, le=11)
    quality: str
    bass: int | None = Field(default=None, ge=0, le=11)
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)


class ChordsIn(BaseModel):
    chords: list[ChordIn]


class ScoreOut(BaseModel):
    tempo_bpm: float
    note_count: int
    urls: dict[str, str]  # orph | musicxml | midi | json → URL signée


class TrackDetailOut(TrackOut):
    asset: AssetOut | None
    job: JobOut | None
    stems: list[StemOut]
    score: ScoreOut | None


# --- Projets ---------------------------------------------------------------


@router.post("/projects", response_model=ProjectOut, status_code=status.HTTP_201_CREATED)
async def create_project(
    body: ProjectIn,
    request: Request,
    user: Annotated[CurrentUser, Depends(current_user)],
) -> ProjectOut:
    async with _sessions(request)() as session:
        owner = await _ensure_user(session, user.email)
        project = models.Project(owner_id=owner.id, name=body.name)
        session.add(project)
        await session.commit()
        return ProjectOut(id=project.id, name=project.name, track_count=0)


@router.get("/projects", response_model=list[ProjectOut])
async def list_projects(
    request: Request, user: Annotated[CurrentUser, Depends(current_user)]
) -> list[ProjectOut]:
    async with _sessions(request)() as session:
        owner = await _ensure_user(session, user.email)
        rows = (
            await session.execute(
                select(models.Project, func.count(models.Track.id))
                .outerjoin(models.Track)
                .where(models.Project.owner_id == owner.id)
                .group_by(models.Project.id)
                .order_by(models.Project.created_at.desc())
            )
        ).all()
        await session.commit()
        return [
            ProjectOut(id=project.id, name=project.name, track_count=count)
            for project, count in rows
        ]


@router.get("/projects/{project_id}/tracks", response_model=list[TrackOut])
async def list_tracks(
    project_id: uuid.UUID,
    request: Request,
    user: Annotated[CurrentUser, Depends(current_user)],
) -> list[TrackOut]:
    async with _sessions(request)() as session:
        project = await _owned_project(session, project_id, user)
        tracks = (
            await session.scalars(
                select(models.Track)
                .where(models.Track.project_id == project.id)
                .order_by(models.Track.created_at.desc())
            )
        ).all()
        return [_track_out(track) for track in tracks]


async def _owned_project(
    session: AsyncSession, project_id: uuid.UUID, user: CurrentUser
) -> models.Project:
    owner = await _ensure_user(session, user.email)
    project = await session.get(models.Project, project_id)
    if project is None or project.owner_id != owner.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "projet introuvable")
    return project


def _track_out(track: models.Track) -> TrackOut:
    return TrackOut(
        id=track.id,
        project_id=track.project_id,
        title=track.title,
        original_filename=track.original_filename,
        status=track.status,
    )


# --- Upload ----------------------------------------------------------------


def _sanitize_filename(name: str) -> str:
    import re

    base = name.rsplit("/", 1)[-1].rsplit("\\", 1)[-1]
    return re.sub(r"[^\w.\- ]", "_", base)[:200]


@router.post(
    "/projects/{project_id}/tracks",
    response_model=TrackOut,
    status_code=status.HTTP_201_CREATED,
)
async def upload_track(
    project_id: uuid.UUID,
    file: UploadFile,
    request: Request,
    user: Annotated[CurrentUser, Depends(current_user)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> TrackOut:
    _limiter(settings).check(client_ip(request))

    filename = _sanitize_filename(file.filename or "sans-nom")
    extension = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if extension not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            f"extension .{extension or '?'} non acceptée",
        )
    content_type = file.content_type or ""
    if content_type and not content_type.startswith(("audio/", "video/")):
        # Le type réel est revalidé par ffprobe à l'analyse (SPEC §11).
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, "type MIME non audio")

    max_bytes = settings.max_upload_mb * 1024 * 1024
    blobs = _blobs(settings)
    import tempfile
    from pathlib import Path

    total = 0
    with tempfile.NamedTemporaryFile(delete=False) as tmp:
        tmp_path = Path(tmp.name)
        while chunk := await file.read(1024 * 1024):
            total += len(chunk)
            if total > max_bytes:
                tmp_path.unlink(missing_ok=True)
                raise HTTPException(
                    status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                    f"fichier > {settings.max_upload_mb} Mo",
                )
            tmp.write(chunk)
    try:
        source_hash = await run_in_threadpool(blobs.put_file, tmp_path)
    finally:
        tmp_path.unlink(missing_ok=True)

    async with _sessions(request)() as session:
        project = await _owned_project(session, project_id, user)
        track = models.Track(
            project_id=project.id,
            title=filename.rsplit(".", 1)[0],
            original_filename=filename,
            source_hash=source_hash,
            status="uploaded",
        )
        session.add(track)
        await session.commit()
        log.info("track_uploaded", track_id=str(track.id), bytes=total)
        return _track_out(track)


# --- Analyse ---------------------------------------------------------------


class AnalyzeOut(BaseModel):
    job_id: uuid.UUID
    state: Literal["pending"]


@router.post(
    "/tracks/{track_id}/analyze",
    response_model=AnalyzeOut,
    status_code=status.HTTP_202_ACCEPTED,
)
async def analyze_track(
    track_id: uuid.UUID,
    request: Request,
    user: Annotated[CurrentUser, Depends(current_user)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AnalyzeOut:
    _limiter(settings).check(client_ip(request))
    async with _sessions(request)() as session:
        track = await _owned_track(session, track_id, user)
        job = models.Job(track_id=track.id, kind="analyze", state="pending")
        session.add(job)
        await session.flush()
        for position, name in enumerate(worker.ANALYSIS_STEPS):
            session.add(
                models.JobStep(job_id=job.id, position=position, name=name, state="pending")
            )
        track.status = "queued"
        await session.commit()
        job_id = job.id

    args = (
        str(job_id),
        str(track_id),
        settings.database_url,
        settings.blob_root,
        settings.separator,
        settings.separator_quality,
        float(settings.max_audio_duration_s),
    )
    if settings.queue == "rq":
        from orphee_common.jobqueue import RqJobQueue

        RqJobQueue(settings.redis_url).enqueue(worker.run_analysis_job, *args, job_id=str(job_id))
    else:
        # File synchrone : exécution dans un thread pour ne pas bloquer l'API.
        asyncio.get_running_loop().run_in_executor(None, lambda: worker.run_analysis_job(*args))
    return AnalyzeOut(job_id=job_id, state="pending")


async def _owned_track(
    session: AsyncSession, track_id: uuid.UUID, user: CurrentUser
) -> models.Track:
    track = await session.get(models.Track, track_id)
    if track is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "piste introuvable")
    await _owned_project(session, track.project_id, user)
    return track


# --- Suivi de job ----------------------------------------------------------


async def _job_out(session: AsyncSession, job: models.Job) -> JobOut:
    steps = (
        await session.scalars(
            select(models.JobStep)
            .where(models.JobStep.job_id == job.id)
            .order_by(models.JobStep.position)
        )
    ).all()
    return JobOut(
        id=job.id,
        state=job.state,
        error=job.error,
        steps=[
            StepOut(
                name=s.name,
                state=s.state,
                progress_permille=s.progress_permille,
                message=s.message,
                cached=s.cached,
            )
            for s in steps
        ],
    )


@router.get("/jobs/{job_id}", response_model=JobOut)
async def get_job(
    job_id: uuid.UUID,
    request: Request,
    user: Annotated[CurrentUser, Depends(current_user)],
) -> JobOut:
    async with _sessions(request)() as session:
        job = await session.get(models.Job, job_id)
        if job is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "job introuvable")
        await _owned_track(session, job.track_id, user)
        return await _job_out(session, job)


@router.websocket("/jobs/{job_id}/stream")
async def job_stream(websocket: WebSocket, job_id: uuid.UUID) -> None:
    """Progression temps réel (sondage base 500 ms → push WS).

    L'authentification passe par le cookie de session envoyé au handshake.
    """
    from app.auth import SESSION_COOKIE, _decode_token  # noqa: PLC0415

    settings = get_settings()
    token = websocket.cookies.get(SESSION_COOKIE)
    try:
        if token is None:
            raise ValueError("cookie absent")
        _decode_token(settings, token)
    except Exception:  # noqa: BLE001 — refus uniforme
        await websocket.close(code=4401)
        return

    await websocket.accept()
    sessions: async_sessionmaker[AsyncSession] = websocket.app.state.db_sessions
    last_payload = ""
    try:
        while True:
            async with sessions() as session:
                job = await session.get(models.Job, job_id)
                if job is None:
                    await websocket.close(code=4404)
                    return
                out = await _job_out(session, job)
            payload = out.model_dump_json()
            if payload != last_payload:
                await websocket.send_text(payload)
                last_payload = payload
            if out.state in ("succeeded", "failed"):
                await websocket.close()
                return
            await asyncio.sleep(0.5)
    except Exception:  # noqa: BLE001 — déconnexion client
        return


# --- Pistes, stems, blobs signés -------------------------------------------


_BLOB_MEDIA_TYPES = {
    "flac": "audio/flac",
    "mp3": "audio/mpeg",
    "orph": "application/octet-stream",
    "musicxml": "application/vnd.recordare.musicxml+xml",
    "midi": "audio/midi",
    "json": "application/json",
}


def _signed_blob_url(settings: Settings, blob_hash: str, media: str = "flac") -> str:
    expires_at = int(time.time()) + settings.signed_url_ttl_seconds
    signature = make_signature(settings.require_secret(), f"blobs/{blob_hash}", expires_at)
    return f"/api/v1/blobs/{blob_hash}?exp={expires_at}&sig={signature}&media={media}"


def _score_out(settings: Settings, score: models.Score) -> ScoreOut:
    return ScoreOut(
        tempo_bpm=score.tempo_bpm,
        note_count=score.note_count,
        urls={
            "orph": _signed_blob_url(settings, score.orph_hash, "orph"),
            "musicxml": _signed_blob_url(settings, score.musicxml_hash, "musicxml"),
            "midi": _signed_blob_url(settings, score.midi_hash, "midi"),
            "json": _signed_blob_url(settings, score.json_hash, "json"),
        },
    )


@router.get("/tracks/{track_id}", response_model=TrackDetailOut)
async def track_detail(
    track_id: uuid.UUID,
    request: Request,
    user: Annotated[CurrentUser, Depends(current_user)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> TrackDetailOut:
    async with _sessions(request)() as session:
        track = await _owned_track(session, track_id, user)
        asset = await session.scalar(
            select(models.AudioAsset).where(models.AudioAsset.track_id == track.id)
        )
        job = await session.scalar(
            select(models.Job)
            .where(models.Job.track_id == track.id)
            .order_by(models.Job.created_at.desc())
            .limit(1)
        )
        stems = (
            await session.scalars(select(models.Stem).where(models.Stem.track_id == track.id))
        ).all()
        score = await session.scalar(select(models.Score).where(models.Score.track_id == track.id))
        return TrackDetailOut(
            **_track_out(track).model_dump(),
            asset=AssetOut.model_validate(asset, from_attributes=True) if asset else None,
            job=await _job_out(session, job) if job else None,
            stems=_stems_out(settings, stems),
            score=_score_out(settings, score) if score else None,
        )


def _stems_out(settings: Settings, stems: Sequence[models.Stem]) -> list[StemOut]:
    order = {
        kind: i for i, kind in enumerate(("drums", "bass", "vocals", "guitar", "piano", "other"))
    }
    return [
        StemOut(
            kind=stem.kind,
            present=stem.present,
            rms_centi_dbfs=stem.rms_centi_dbfs,
            separator=stem.separator,
            url=_signed_blob_url(settings, stem.blob_hash),
        )
        for stem in sorted(stems, key=lambda s: order.get(s.kind, 99))
    ]


@router.get("/tracks/{track_id}/stems", response_model=list[StemOut])
async def track_stems(
    track_id: uuid.UUID,
    request: Request,
    user: Annotated[CurrentUser, Depends(current_user)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> list[StemOut]:
    async with _sessions(request)() as session:
        track = await _owned_track(session, track_id, user)
        stems = (
            await session.scalars(select(models.Stem).where(models.Stem.track_id == track.id))
        ).all()
        return _stems_out(settings, stems)


@router.get("/blobs/{blob_hash}")
async def serve_blob(
    blob_hash: str,
    exp: int,
    sig: str,
    settings: Annotated[Settings, Depends(get_settings)],
    media: str = "flac",
) -> FileResponse:
    """Sert un blob sous signature HMAC à expiration (pas de session requise :
    l'URL signée EST l'autorisation — utilisable par <audio src=…>).
    `media` ne fait que choisir le Content-Type (liste blanche)."""
    if not verify_signature(settings.require_secret(), f"blobs/{blob_hash}", exp, sig):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "signature invalide ou expirée")
    try:
        path = _blobs(settings).path_of(blob_hash)
    except (BlobMissingError, ValueError) as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "blob introuvable") from exc
    media_type = _BLOB_MEDIA_TYPES.get(media, "application/octet-stream")
    return FileResponse(path, media_type=media_type)


# --- Grille d'accords (M3) --------------------------------------------------


def _score_row_or_404(score: models.Score | None) -> models.Score:
    if score is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "pas de partition — lancer une analyse")
    return score


def _summary_of(settings: Settings, score: models.Score) -> dict[str, object]:
    import json as _json

    with _blobs(settings).open(score.json_hash) as handle:
        return _json.load(handle)  # type: ignore[no-any-return]


@router.get("/tracks/{track_id}/chords")
async def track_chords(
    track_id: uuid.UUID,
    request: Request,
    user: Annotated[CurrentUser, Depends(current_user)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, object]:
    """Grille d'accords lettrée + tonalité, extraites du résumé de partition."""
    async with _sessions(request)() as session:
        track = await _owned_track(session, track_id, user)
        score = _score_row_or_404(
            await session.scalar(select(models.Score).where(models.Score.track_id == track.id))
        )
    summary = _summary_of(settings, score)
    return {"key": summary.get("key"), "chords": summary.get("chords", [])}


@router.patch("/tracks/{track_id}/chords")
async def patch_chords(
    track_id: uuid.UUID,
    body: ChordsIn,
    request: Request,
    user: Annotated[CurrentUser, Depends(current_user)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, object]:
    """Corrections manuelles de la grille (SPEC §4.9 PATCH score) : les quatre
    formats sont refabriqués depuis le `.orph` existant (timings bruts
    préservés) et re-servis sous de nouvelles URLs signées."""
    from orphee_transcribe.score_build import rebuild_with_chords
    from orphee_transcribe.tonal import NO_CHORD_BASS, QUALITY_NAMES, ChordSegment

    segments: list[ChordSegment] = []
    for chord in body.chords:
        if chord.quality not in QUALITY_NAMES:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_ENTITY,
                f"quality inconnue : {chord.quality!r} (attendu : {', '.join(QUALITY_NAMES)})",
            )
        if chord.end_tick <= chord.start_tick:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "end_tick <= start_tick")
        segments.append(
            ChordSegment(
                start_tick=chord.start_tick,
                end_tick=chord.end_tick,
                root=0 if chord.quality == "N" else chord.root,
                quality=chord.quality,
                bass=NO_CHORD_BASS if chord.bass is None or chord.quality == "N" else chord.bass,
                confidence=chord.confidence,
            )
        )

    blobs = _blobs(settings)
    async with _sessions(request)() as session:
        track = await _owned_track(session, track_id, user)
        score = _score_row_or_404(
            await session.scalar(select(models.Score).where(models.Score.track_id == track.id))
        )
        with blobs.open(score.orph_hash) as handle:
            orph_bytes = handle.read()

        rebuilt = await run_in_threadpool(rebuild_with_chords, orph_bytes, segments)
        score.orph_hash = blobs.put_bytes(rebuilt.orph)
        score.musicxml_hash = blobs.put_bytes(rebuilt.musicxml)
        score.midi_hash = blobs.put_bytes(rebuilt.midi)
        score.json_hash = blobs.put_bytes(rebuilt.json_summary)
        score.generator = "orphee.transcribe/0.1.0+edited"
        await session.commit()
        json_hash = score.json_hash

    import json as _json

    with blobs.open(json_hash) as handle:
        summary = _json.load(handle)
    log.info("chords_edited", track_id=str(track_id), chords=len(segments))
    return {"key": summary.get("key"), "chords": summary.get("chords", [])}
