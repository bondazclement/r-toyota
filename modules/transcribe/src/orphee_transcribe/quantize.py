"""Quantification adaptative (SPEC §4.7).

Grille 1/16 par défaut ; la grille 1/12 (triolets) est testée et retenue si
elle réduit l'erreur quadratique de placement. La force est paramétrable
(0 = brut, 1 = strict) et les timings bruts sont TOUJOURS préservés
(`raw_onset_us`) : la quantification n'est jamais destructrice.
"""

from __future__ import annotations

from dataclasses import dataclass

from orphee_transcribe.engines import NoteEvent
from orphee_transcribe.rhythm import PPQ, TempoMap

GRID_SIXTEENTH = PPQ // 4  # 240 ticks
GRID_TRIPLET = PPQ // 3  # 320 ticks (croche de triolet)

MIN_NOTE_S = 0.03
MIN_VELOCITY = 8


@dataclass(frozen=True)
class QuantizedNote:
    tick: int
    duration: int
    pitch: int
    velocity: int
    raw_onset_us: int
    confidence: int  # 0-255


def _grid_error(ticks: list[int], grid: int) -> float:
    return sum((tick - grid * round(tick / grid)) ** 2 for tick in ticks) / max(1, len(ticks))


def choose_grid(onset_ticks: list[int]) -> int:
    """1/16 par défaut ; 1/12 si elle réduit l'erreur quadratique (SPEC §4.7)."""
    if not onset_ticks:
        return GRID_SIXTEENTH
    if _grid_error(onset_ticks, GRID_TRIPLET) < _grid_error(onset_ticks, GRID_SIXTEENTH):
        return GRID_TRIPLET
    return GRID_SIXTEENTH


def quantize(
    events: list[NoteEvent], tempo_map: TempoMap, strength: float = 1.0
) -> list[QuantizedNote]:
    # Filtres SPEC §4.7 : notes trop courtes ou de vélocité négligeable.
    events = [e for e in events if e.duration_s >= MIN_NOTE_S and e.velocity >= MIN_VELOCITY]
    raw_ticks = [tempo_map.seconds_to_ticks(e.onset_s) for e in events]
    grid = choose_grid(raw_ticks)

    notes: list[QuantizedNote] = []
    for event, raw_tick in zip(events, raw_ticks, strict=True):
        snapped = grid * round(raw_tick / grid)
        tick = max(0, round(raw_tick + (snapped - raw_tick) * strength))
        end_raw = tempo_map.seconds_to_ticks(event.onset_s + event.duration_s)
        # Durée alignée sur la grille : indispensable à la notation (MusicXML
        # ne sait pas écrire une durée de 173/960 de noire). Le brut reste
        # dans raw_onset_us.
        duration = grid * max(1, round((end_raw - raw_tick) / grid))
        notes.append(
            QuantizedNote(
                tick=tick,
                duration=duration,
                pitch=event.pitch,
                velocity=event.velocity,
                raw_onset_us=max(0, round(event.onset_s * 1_000_000)),
                confidence=max(0, min(255, round(event.confidence * 255))),
            )
        )

    # Fusion des répétitions parasites : même hauteur, quasi même tick.
    notes.sort(key=lambda n: (n.tick, n.pitch))
    merged: list[QuantizedNote] = []
    for note in notes:
        if merged and merged[-1].pitch == note.pitch and note.tick - merged[-1].tick < grid // 2:
            continue
        merged.append(note)
    return merged
