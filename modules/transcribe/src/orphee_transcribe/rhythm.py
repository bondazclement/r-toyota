"""Analyse rythmique (SPEC §4.3) : interface `BeatTracker` + carte de tempo.

`LibrosaBeatTracker` est le repli déterministe imposé par la SPEC ;
`beat_this` (état de l'art, torch) se branchera derrière la même interface
sur le serveur. La `TempoMap` convertit les secondes en ticks PPQ 960 par
interpolation linéaire entre beats — le rubato est donc préservé.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol, runtime_checkable

PPQ = 960


@dataclass(frozen=True)
class BeatAnalysis:
    tempo_bpm: float
    beat_times_s: list[float]  # au moins 2 beats, strictement croissants


@runtime_checkable
class BeatTracker(Protocol):
    name: str
    version: str

    def track(self, pcm_path: Path) -> BeatAnalysis: ...


class LibrosaBeatTracker:
    """Repli déterministe : `librosa.beat.beat_track` (SPEC §4.3)."""

    name = "librosa"
    version = "1"

    def track(self, pcm_path: Path) -> BeatAnalysis:
        import librosa
        import numpy as np

        y, sr = librosa.load(pcm_path, sr=22050, mono=True)
        tempo, beat_frames = librosa.beat.beat_track(y=y, sr=sr, trim=False)
        beat_times = librosa.frames_to_time(beat_frames, sr=sr).tolist()
        tempo_bpm = float(np.atleast_1d(tempo)[0])
        if len(beat_times) < 2:
            # Signal trop court/arythmique : grille régulière au tempo estimé.
            period = 60.0 / (tempo_bpm if tempo_bpm > 0 else 120.0)
            duration = len(y) / sr
            beat_times = [i * period for i in range(max(2, int(duration / period) + 1))]
            tempo_bpm = 60.0 / period
        return BeatAnalysis(tempo_bpm=tempo_bpm, beat_times_s=beat_times)


class TempoMap:
    """Beats (secondes) ↔ ticks : le beat i est au tick i·PPQ, linéaire entre."""

    def __init__(self, beat_times_s: list[float]) -> None:
        if len(beat_times_s) < 2:
            raise ValueError("au moins deux beats requis")
        self.beats = beat_times_s

    def seconds_to_ticks(self, t: float) -> int:
        beats = self.beats
        if t <= beats[0]:
            # Extrapolation avant le premier beat, bornée à 0.
            period = beats[1] - beats[0]
            return max(0, round(PPQ * (1 + (t - beats[1]) / period)))
        for i in range(1, len(beats)):
            if t <= beats[i]:
                frac = (t - beats[i - 1]) / (beats[i] - beats[i - 1])
                return round(PPQ * (i - 1 + frac))
        period = beats[-1] - beats[-2]
        return round(PPQ * (len(beats) - 1 + (t - beats[-1]) / period))

    def tempo_points(self) -> list[tuple[int, int]]:
        """[(tick, micros_per_quarter)] pour le `.orph` — un point par beat,
        fusionnés quand le tempo est stable (±0,5 %)."""
        points: list[tuple[int, int]] = []
        last_mpq = 0
        for i in range(len(self.beats) - 1):
            mpq = round((self.beats[i + 1] - self.beats[i]) * 1_000_000)
            mpq = max(1, mpq)
            if not points or abs(mpq - last_mpq) > last_mpq * 0.005:
                points.append((i * PPQ, mpq))
                last_mpq = mpq
        return points
