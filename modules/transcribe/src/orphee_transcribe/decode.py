"""Décodage & normalisation (SPEC §4.2) : ffprobe → ffmpeg sandboxé → mesures.

Sortie : WAV PCM float32 44 100 Hz (stéréo conservée, downmix si > 2 canaux),
sonie LUFS mesurée (jamais appliquée), métadonnées de tags. `ffmpeg`/`ffprobe`
sont exécutés en sous-processus avec limites de ressources (SPEC §11).
"""

from __future__ import annotations

import json
import resource
import subprocess
from dataclasses import dataclass
from pathlib import Path

TARGET_SAMPLE_RATE = 44_100
DEFAULT_MAX_DURATION_S = 15 * 60
_SUBPROCESS_TIMEOUT_S = 300
_RLIMIT_AS_BYTES = 2 * 1024**3
_RLIMIT_CPU_S = 240


class UnsupportedMediaError(ValueError):
    """Fichier refusé, avec le détail du codec/conteneur (SPEC §4.2)."""

    def __init__(self, reason: str, codec: str = "", container: str = "") -> None:
        super().__init__(reason)
        self.reason = reason
        self.codec = codec
        self.container = container


@dataclass(frozen=True)
class ProbeResult:
    codec: str
    container: str
    duration_s: float
    sample_rate: int
    channels: int


@dataclass(frozen=True)
class DecodeResult:
    pcm_path: Path
    probe: ProbeResult
    out_channels: int
    downmixed: bool
    lufs_centi: int | None
    title: str
    artist: str


def _limit_resources() -> None:
    resource.setrlimit(resource.RLIMIT_AS, (_RLIMIT_AS_BYTES, _RLIMIT_AS_BYTES))
    resource.setrlimit(resource.RLIMIT_CPU, (_RLIMIT_CPU_S, _RLIMIT_CPU_S))


def _run(cmd: list[str]) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(
        cmd,
        capture_output=True,
        timeout=_SUBPROCESS_TIMEOUT_S,
        preexec_fn=_limit_resources,
        check=False,
    )


def probe(path: Path, max_duration_s: float = DEFAULT_MAX_DURATION_S) -> ProbeResult:
    """Validation par sondage AVANT tout décodage complet (SPEC §4.2)."""
    proc = _run(
        [
            "ffprobe",
            "-v",
            "error",
            "-print_format",
            "json",
            "-show_format",
            "-show_streams",
            str(path),
        ]
    )
    if proc.returncode != 0:
        raise UnsupportedMediaError(
            f"media illisible : {proc.stderr.decode('utf-8', 'replace').strip()[:300]}"
        )
    info = json.loads(proc.stdout)
    audio_streams = [s for s in info.get("streams", []) if s.get("codec_type") == "audio"]
    container = str(info.get("format", {}).get("format_name", ""))
    if not audio_streams:
        raise UnsupportedMediaError("aucune piste audio", container=container)
    stream = audio_streams[0]
    codec = str(stream.get("codec_name", "inconnu"))
    duration_s = float(stream.get("duration") or info.get("format", {}).get("duration") or 0.0)
    if duration_s <= 0:
        raise UnsupportedMediaError("durée indéterminée", codec=codec, container=container)
    if duration_s > max_duration_s:
        raise UnsupportedMediaError(
            f"durée {duration_s:.0f}s > maximum {max_duration_s:.0f}s",
            codec=codec,
            container=container,
        )
    return ProbeResult(
        codec=codec,
        container=container,
        duration_s=duration_s,
        sample_rate=int(stream.get("sample_rate") or 0),
        channels=int(stream.get("channels") or 0),
    )


def decode(
    source: Path, out_dir: Path, max_duration_s: float = DEFAULT_MAX_DURATION_S
) -> DecodeResult:
    """Décode vers WAV float32 44.1 kHz ; mesure LUFS ; lit les tags."""
    probed = probe(source, max_duration_s=max_duration_s)

    downmixed = probed.channels > 2
    out_channels = 2 if probed.channels >= 2 else 1
    pcm_path = out_dir / "decoded.wav"
    cmd = [
        "ffmpeg",
        "-v",
        "error",
        "-y",
        "-i",
        str(source),
        "-vn",  # extraction audio des conteneurs vidéo
        "-map",
        "a:0",
        "-ar",
        str(TARGET_SAMPLE_RATE),
        "-ac",
        str(out_channels),
        "-c:a",
        "pcm_f32le",
        str(pcm_path),
    ]
    proc = _run(cmd)
    if proc.returncode != 0:
        raise UnsupportedMediaError(
            f"échec de décodage ({probed.codec}) : "
            f"{proc.stderr.decode('utf-8', 'replace').strip()[:300]}",
            codec=probed.codec,
            container=probed.container,
        )

    lufs_centi = _measure_lufs_centi(pcm_path)
    title, artist = _read_tags(source)
    return DecodeResult(
        pcm_path=pcm_path,
        probe=probed,
        out_channels=out_channels,
        downmixed=downmixed,
        lufs_centi=lufs_centi,
        title=title,
        artist=artist,
    )


def _measure_lufs_centi(pcm_path: Path) -> int | None:
    """LUFS intégré ×100 — mesuré et stocké, jamais appliqué (SPEC §4.2)."""
    import numpy as np
    import pyloudnorm
    import soundfile

    data, rate = soundfile.read(pcm_path, dtype="float32")
    if len(data) < rate // 2:  # < 0,5 s : mesure non significative
        return None
    loudness = pyloudnorm.Meter(rate).integrated_loudness(np.asarray(data))
    if not np.isfinite(loudness):
        return None
    return int(round(loudness * 100))


def _read_tags(source: Path) -> tuple[str, str]:
    from tinytag import TinyTag

    try:
        tag = TinyTag.get(source)
    except Exception:  # noqa: BLE001 — tags illisibles = simplement absents
        return "", ""
    return (tag.title or "").strip(), (tag.artist or "").strip()
