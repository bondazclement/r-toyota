"""Pipeline d'ingestion M1 : decode → separate, reprenable et mis en cache.

Chaque étape publie sa progression via un callback et possède une clé de cache
`étape/{hash contenu}/{impl}-{version}` (SPEC §4.9) : relancer une analyse ne
refait pas la séparation si les stems du même PCM par le même séparateur sont
déjà connus (le stockage du cache — base de données — appartient à l'hôte,
injecté via `stem_cache_get`).
"""

from __future__ import annotations

import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from orphee_common.blobstore import BlobStore

from orphee_transcribe.decode import DecodeResult, decode
from orphee_transcribe.separate import SourceSeparator, StemName

PIPELINE_VERSION = "1"


@dataclass(frozen=True)
class ProgressEvent:
    step: str  # "decode" | "separate"
    state: str  # "running" | "succeeded" | "failed"
    progress_permille: int
    message: str = ""
    cache_key: str = ""
    cached: bool = False


ProgressCallback = Callable[[ProgressEvent], None]


@dataclass(frozen=True)
class StemRecord:
    kind: StemName
    blob_hash: str
    present: bool
    rms_centi_dbfs: int


@dataclass(frozen=True)
class IngestResult:
    source_hash: str
    pcm_hash: str
    decoded: DecodeResult
    separator_name: str
    separator_version: str
    stems: list[StemRecord]
    separate_cached: bool


StemCacheGet = Callable[[str], list[StemRecord] | None]


def separate_cache_key(pcm_hash: str, separator_name: str, separator_version: str) -> str:
    return f"separate/{pcm_hash}/{separator_name}-{separator_version}/v{PIPELINE_VERSION}"


def run_ingest(
    source_path: Path,
    source_hash: str,
    blobs: BlobStore,
    separator: SourceSeparator,
    progress: ProgressCallback,
    stem_cache_get: StemCacheGet | None = None,
    max_duration_s: float | None = None,
) -> IngestResult:
    """Exécute decode → separate ; les artefacts vont dans le BlobStore."""
    with tempfile.TemporaryDirectory(prefix="orphee-ingest-") as tmp:
        workdir = Path(tmp)

        decode_key = f"decode/{source_hash}/ffmpeg/v{PIPELINE_VERSION}"
        progress(ProgressEvent("decode", "running", 0, cache_key=decode_key))
        try:
            kwargs = {} if max_duration_s is None else {"max_duration_s": max_duration_s}
            decoded = decode(source_path, workdir, **kwargs)
        except Exception as exc:
            progress(ProgressEvent("decode", "failed", 0, message=str(exc)))
            raise
        pcm_hash = blobs.put_file(decoded.pcm_path)
        progress(ProgressEvent("decode", "succeeded", 1000, cache_key=decode_key))

        separate_key = separate_cache_key(pcm_hash, separator.name, separator.version)
        cached_stems = stem_cache_get(separate_key) if stem_cache_get else None
        if cached_stems is not None:
            progress(
                ProgressEvent("separate", "succeeded", 1000, cache_key=separate_key, cached=True)
            )
            return IngestResult(
                source_hash=source_hash,
                pcm_hash=pcm_hash,
                decoded=decoded,
                separator_name=separator.name,
                separator_version=separator.version,
                stems=cached_stems,
                separate_cached=True,
            )

        progress(ProgressEvent("separate", "running", 0, cache_key=separate_key))
        try:
            separated = separator.separate(decoded.pcm_path, workdir)
        except Exception as exc:
            progress(ProgressEvent("separate", "failed", 0, message=str(exc)))
            raise

        stems: list[StemRecord] = []
        for index, stem in enumerate(separated):
            flac_path = workdir / f"{stem.kind}.flac"
            _encode_flac(stem.path, flac_path)
            blob_hash = blobs.put_file(flac_path)
            stems.append(
                StemRecord(
                    kind=stem.kind,
                    blob_hash=blob_hash,
                    present=stem.present,
                    rms_centi_dbfs=stem.rms_centi_dbfs,
                )
            )
            progress(
                ProgressEvent(
                    "separate",
                    "running",
                    int((index + 1) * 1000 / len(separated)),
                    cache_key=separate_key,
                )
            )
        progress(ProgressEvent("separate", "succeeded", 1000, cache_key=separate_key))

    return IngestResult(
        source_hash=source_hash,
        pcm_hash=pcm_hash,
        decoded=decoded,
        separator_name=separator.name,
        separator_version=separator.version,
        stems=stems,
        separate_cached=False,
    )


def _encode_flac(wav_path: Path, flac_path: Path) -> None:
    """FLAC 24 bits — compact et sans perte pour l'écoute des stems."""
    import soundfile

    data, rate = soundfile.read(wav_path, dtype="float32", always_2d=True)
    soundfile.write(flac_path, data, rate, format="FLAC", subtype="PCM_24")


# --- M2 : rythme, transcription, quantification, partition -------------------


from orphee_transcribe.engines import TranscriptionHints, transcriber_for  # noqa: E402
from orphee_transcribe.quantize import quantize  # noqa: E402
from orphee_transcribe.rhythm import BeatAnalysis, LibrosaBeatTracker, TempoMap  # noqa: E402
from orphee_transcribe.score_build import BuiltScore, ScoreTrack, build_score  # noqa: E402
from orphee_transcribe.tonal import (  # noqa: E402
    ChordSegment,
    KeyEstimate,
    estimate_key,
    make_chord_recognizer,
)

ANALYSIS_STEP_NAMES = ("decode", "separate", "rhythm", "transcribe", "tonal", "quantize")


@dataclass(frozen=True)
class AnalysisResult:
    ingest: IngestResult
    beats: BeatAnalysis
    key: KeyEstimate | None
    chords: list[ChordSegment]
    score: BuiltScore


def run_analysis(
    source_path: Path,
    source_hash: str,
    blobs: BlobStore,
    separator: SourceSeparator,
    progress: ProgressCallback,
    stem_cache_get: StemCacheGet | None = None,
    max_duration_s: float | None = None,
    title: str = "",
) -> AnalysisResult:
    """Pipeline M1+M2 : decode → separate → rhythm → transcribe → quantize.

    La transcription lit les stems depuis le BlobStore (FLAC), ce qui rend le
    chemin identique que la séparation vienne du cache ou non. La mise en
    cache de la transcription elle-même viendra avec son re-scoring (M3+).
    """
    ingest = run_ingest(
        source_path,
        source_hash,
        blobs,
        separator,
        progress,
        stem_cache_get=stem_cache_get,
        max_duration_s=max_duration_s,
    )
    pcm_path = blobs.path_of(ingest.pcm_hash)

    tracker = LibrosaBeatTracker()
    rhythm_key = f"rhythm/{ingest.pcm_hash}/{tracker.name}-{tracker.version}"
    progress(ProgressEvent("rhythm", "running", 0, cache_key=rhythm_key))
    try:
        beats = tracker.track(pcm_path)
    except Exception as exc:
        progress(ProgressEvent("rhythm", "failed", 0, message=str(exc)))
        raise
    progress(ProgressEvent("rhythm", "succeeded", 1000, cache_key=rhythm_key))

    present = [stem for stem in ingest.stems if stem.present]
    progress(ProgressEvent("transcribe", "running", 0))
    hints = TranscriptionHints(beats=beats)
    events_by_stem = {}
    try:
        for index, stem in enumerate(present):
            engine = transcriber_for(stem.kind)
            events_by_stem[stem.kind] = engine.transcribe(blobs.path_of(stem.blob_hash), hints)
            progress(
                ProgressEvent(
                    "transcribe",
                    "running",
                    int((index + 1) * 1000 / max(1, len(present))),
                    message=f"{stem.kind} : {engine.name}",
                )
            )
    except Exception as exc:
        progress(ProgressEvent("transcribe", "failed", 0, message=str(exc)))
        raise
    progress(ProgressEvent("transcribe", "succeeded", 1000))

    recognizer = make_chord_recognizer()
    tonal_key = f"tonal/{ingest.pcm_hash}/{recognizer.name}-{recognizer.version}"
    progress(ProgressEvent("tonal", "running", 0, cache_key=tonal_key))
    key: KeyEstimate | None = None
    chords: list[ChordSegment] = []
    try:
        key = estimate_key(pcm_path)
        chords = recognizer.recognize(pcm_path, beats, key, bass_events=events_by_stem.get("bass"))
    except Exception as exc:
        progress(ProgressEvent("tonal", "failed", 0, message=str(exc)))
        raise
    progress(ProgressEvent("tonal", "succeeded", 1000, message=key.label, cache_key=tonal_key))

    progress(ProgressEvent("quantize", "running", 0))
    try:
        tempo_map = TempoMap(beats.beat_times_s)
        tracks = [
            ScoreTrack(stem=kind, notes=quantize(events, tempo_map))
            for kind, events in events_by_stem.items()
        ]
        score = build_score(tracks, tempo_map, beats.tempo_bpm, title or "Sans titre", chords, key)
    except Exception as exc:
        progress(ProgressEvent("quantize", "failed", 0, message=str(exc)))
        raise
    progress(ProgressEvent("quantize", "succeeded", 1000))

    return AnalysisResult(ingest=ingest, beats=beats, key=key, chords=chords, score=score)
