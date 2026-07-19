"""Séparation de sources (SPEC §4.5) — interface `SourceSeparator` enfichable.

- `BandSplitSeparator` : repli trivial et déterministe (filtres de Butterworth
  par bandes de fréquences) — pour les tests hermétiques et le mode dégradé.
  Il ne « sépare » pas réellement les instruments : il garantit le contrat.
- `DemucsSeparator` : htdemucs_6s (repli htdemucs 4 stems), import paresseux
  derrière l'extra `demucs` ; détecte CUDA sans en dépendre.

La détection de présence (RMS relatif < −45 dBFS ⇒ stem absent) évite les
partitions fantômes (SPEC §4.5) et s'applique quel que soit le séparateur.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal, Protocol, runtime_checkable

if TYPE_CHECKING:
    import numpy as np

StemName = Literal["drums", "bass", "vocals", "guitar", "piano", "other"]
STEM_KINDS: tuple[StemName, ...] = ("drums", "bass", "vocals", "guitar", "piano", "other")

PRESENCE_THRESHOLD_DB = -45.0


@dataclass(frozen=True)
class SeparatedStem:
    kind: StemName
    path: Path  # WAV float32 44.1 kHz
    present: bool
    rms_centi_dbfs: int  # RMS relatif au mixage, ×100


@runtime_checkable
class SourceSeparator(Protocol):
    """Capacité de séparation ; `name`/`version` entrent dans la clé de cache."""

    name: str
    version: str

    def separate(self, pcm_path: Path, out_dir: Path) -> list[SeparatedStem]: ...


def _rms(data: np.ndarray) -> float:  # noqa: F821 — annotation str, numpy importé localement
    import numpy as np

    return float(np.sqrt(np.mean(np.square(data), dtype=np.float64)))


def presence(mix_rms: float, stem_rms: float) -> tuple[bool, int]:
    """(présent ?, RMS relatif en centi-dBFS) selon le seuil SPEC §4.5."""
    import math

    if mix_rms <= 0 or stem_rms <= 0:
        return False, -9999
    relative_db = 20.0 * math.log10(stem_rms / mix_rms)
    relative_db = max(relative_db, -99.99)
    return relative_db >= PRESENCE_THRESHOLD_DB, int(round(relative_db * 100))


class BandSplitSeparator:
    """Repli déterministe : 6 bandes de fréquences fixes → 6 stems.

    drums←aigu bruité n'existe pas ici : le découpage est arbitraire mais
    stable et documenté ; seul le CONTRAT (6 fichiers, présence, RMS) compte.
    """

    name = "bandsplit"
    version = "1"

    _BANDS: dict[StemName, tuple[float | None, float | None]] = {
        "bass": (None, 150.0),
        "drums": (150.0, 400.0),
        "piano": (400.0, 1000.0),
        "guitar": (1000.0, 2500.0),
        "vocals": (2500.0, 6000.0),
        "other": (6000.0, None),
    }

    def separate(self, pcm_path: Path, out_dir: Path) -> list[SeparatedStem]:
        import numpy as np
        import soundfile
        from scipy.signal import butter, sosfiltfilt

        mix, rate = soundfile.read(pcm_path, dtype="float32", always_2d=True)
        mix_rms = _rms(mix)
        nyquist = rate / 2.0

        stems: list[SeparatedStem] = []
        for kind in STEM_KINDS:
            low, high = self._BANDS[kind]
            if low is None:
                sos = butter(4, (high or nyquist * 0.9) / nyquist, "lowpass", output="sos")
            elif high is None:
                sos = butter(4, low / nyquist, "highpass", output="sos")
            else:
                sos = butter(4, (low / nyquist, high / nyquist), "bandpass", output="sos")
            data = sosfiltfilt(sos, mix, axis=0).astype(np.float32)

            path = out_dir / f"{kind}.wav"
            soundfile.write(path, data, rate, subtype="FLOAT")
            is_present, rms_centi = presence(mix_rms, _rms(data))
            stems.append(
                SeparatedStem(kind=kind, path=path, present=is_present, rms_centi_dbfs=rms_centi)
            )
        return stems


class DemucsSeparator:
    """Demucs v4 — htdemucs_6s (6 stems), repli htdemucs (4 stems) (SPEC §4.5).

    overlap 0.25 ; shifts=1 (5 en mode qualité) ; CUDA utilisé si présent.
    En repli 4 stems, guitar/piano sont émis silencieux (absents).
    """

    def __init__(self, quality: bool = False) -> None:
        self.quality = quality
        self.name = "demucs"
        self._model: Any = None
        self.version = "htdemucs_6s"

    def _load(self) -> object:
        if self._model is None:
            from demucs.pretrained import get_model

            try:
                self._model = get_model("htdemucs_6s")
            except Exception:  # noqa: BLE001 — modèle 6 stems indisponible : repli documenté
                self._model = get_model("htdemucs")
                self.version = "htdemucs"
        return self._model

    def separate(self, pcm_path: Path, out_dir: Path) -> list[SeparatedStem]:
        import numpy as np
        import soundfile
        import torch
        from demucs.apply import apply_model

        model: Any = self._load()
        device = "cuda" if torch.cuda.is_available() else "cpu"

        mix_np, rate = soundfile.read(pcm_path, dtype="float32", always_2d=True)
        mix_rms = _rms(mix_np)
        wav = torch.from_numpy(mix_np.T)  # (canaux, échantillons)
        if wav.shape[0] == 1:
            wav = wav.repeat(2, 1)

        with torch.no_grad():
            sources = apply_model(
                model,
                wav[None],
                device=device,
                overlap=0.25,
                shifts=5 if self.quality else 1,
                split=True,
            )[0]

        by_name = dict(zip(model.sources, sources, strict=True))
        stems: list[SeparatedStem] = []
        for kind in STEM_KINDS:
            if kind in by_name:
                data = by_name[kind].cpu().numpy().T.astype(np.float32)
            else:  # repli 4 stems : guitar/piano manquants → silence, absent
                data = np.zeros_like(mix_np)
            path = out_dir / f"{kind}.wav"
            soundfile.write(path, data, rate, subtype="FLOAT")
            is_present, rms_centi = presence(mix_rms, _rms(data))
            stems.append(
                SeparatedStem(kind=kind, path=path, present=is_present, rms_centi_dbfs=rms_centi)
            )
        return stems


def make_separator(kind: str, quality: bool = False) -> SourceSeparator:
    """Fabrique configurée par `ORPHEE_SEPARATOR` (bandsplit | demucs)."""
    if kind == "bandsplit":
        return BandSplitSeparator()
    if kind == "demucs":
        return DemucsSeparator(quality=quality)
    raise ValueError(f"séparateur inconnu : {kind!r}")
