"""Rendu hors-ligne pour l'indexation (SPEC §7.3, §4.8).

Grille : hauteurs (C2, F2, C3, F3, C4, F4, C5, C6) × dynamiques (pp, mf, ff).
Deux moteurs derrière le même `Protocol` :

- `FluidSynthRenderer` : sources SF2 — un seul processus FluidSynth par
  instrument (toute la grille dans un MIDI, réverbe/chorus coupés, tranches
  découpées ensuite) ;
- `SamplerRenderer` : paquets `.orphinst` — sampler maison déterministe
  (zone par hauteur/vélocité, transposition par ré-échantillonnage, boucle,
  enveloppe), même chemin que jouera `orphee-core`.

sfizz n'existe ni en paquet Ubuntu ni en wheel : il reste branchable derrière
`Renderer` (ADR-0006).
"""

from __future__ import annotations

import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, Protocol, runtime_checkable

if TYPE_CHECKING:
    import numpy as np

from orph_inst.model import Orphinst, Zone

from orphee_instruments.library import SourceRef

RENDER_SR = 22050
PITCH_GRID: tuple[int, ...] = (36, 41, 48, 53, 60, 65, 72, 84)  # C2 F2 C3 F3 C4 F4 C5 C6
DYNAMICS: tuple[tuple[str, int], ...] = (("pp", 32), ("mf", 80), ("ff", 112))
NOTE_SECONDS = 1.5
SLOT_SECONDS = 2.0  # note + queue de résonance, avant la tranche suivante


@dataclass(frozen=True)
class RenderedNote:
    pitch: int
    dynamic: str  # pp | mf | ff
    velocity: int
    audio: np.ndarray[Any, Any]  # mono float32 @ RENDER_SR
    sample_rate: int


@runtime_checkable
class Renderer(Protocol):
    name: str
    version: str

    def render_grid(self, source: SourceRef) -> list[RenderedNote]: ...

    def render_note(self, source: SourceRef, pitch: int, velocity: int) -> RenderedNote: ...


def grid_points() -> list[tuple[int, str, int]]:
    return [(pitch, name, velocity) for pitch in PITCH_GRID for name, velocity in DYNAMICS]


class FluidSynthRenderer:
    """Rendu SF2 par le binaire `fluidsynth` (LGPL-2.1, sous-processus)."""

    name = "fluidsynth"
    version = "2"

    def render_grid(self, source: SourceRef) -> list[RenderedNote]:
        points = grid_points()
        audio = self._render_points(source, points)
        return [
            RenderedNote(pitch, dynamic, velocity, segment, RENDER_SR)
            for (pitch, dynamic, velocity), segment in zip(points, audio, strict=True)
        ]

    def render_note(self, source: SourceRef, pitch: int, velocity: int) -> RenderedNote:
        [audio] = self._render_points(source, [(pitch, "custom", velocity)])
        return RenderedNote(pitch, "custom", velocity, audio, RENDER_SR)

    def _render_points(
        self, source: SourceRef, points: list[tuple[int, str, int]]
    ) -> list[np.ndarray[Any, Any]]:
        import numpy as np
        import pretty_midi
        import soundfile

        if source.kind != "sf2":
            raise ValueError("FluidSynthRenderer ne rend que des sources sf2")

        pm = pretty_midi.PrettyMIDI(initial_tempo=120.0)
        instrument = pretty_midi.Instrument(
            program=source.program if source.bank != 128 else 0,
            is_drum=source.bank == 128,
        )
        for index, (pitch, _, velocity) in enumerate(points):
            start = index * SLOT_SECONDS
            instrument.notes.append(
                pretty_midi.Note(
                    velocity=velocity, pitch=pitch, start=start, end=start + NOTE_SECONDS
                )
            )
        pm.instruments.append(instrument)

        with tempfile.TemporaryDirectory(prefix="orphee-render-") as tmp:
            midi_path = Path(tmp) / "grid.mid"
            wav_path = Path(tmp) / "grid.wav"
            pm.write(str(midi_path))
            subprocess.run(
                [
                    "fluidsynth",
                    "-ni",
                    "-R",
                    "0",  # réverbe coupée : tranches propres
                    "-C",
                    "0",
                    "-g",
                    "0.8",
                    "-F",
                    str(wav_path),
                    "-r",
                    str(RENDER_SR),
                    source.path,
                    str(midi_path),
                ],
                check=True,
                capture_output=True,
                timeout=120,
            )
            data, rate = soundfile.read(wav_path, dtype="float32", always_2d=True)
        mono = data.mean(axis=1)
        slot = round(SLOT_SECONDS * rate)
        segments: list[np.ndarray[Any, Any]] = []
        for index in range(len(points)):
            segment = mono[index * slot : (index + 1) * slot]
            if len(segment) < slot:  # dernière tranche : compléter en silence
                segment = np.pad(segment, (0, slot - len(segment)))
            segments.append(segment.astype(np.float32))
        return segments


class SamplerRenderer:
    """Sampler `.orphinst` déterministe (transposition, boucle, enveloppe)."""

    name = "orphinst-sampler"
    version = "1"

    def render_grid(self, source: SourceRef) -> list[RenderedNote]:
        notes = []
        for pitch, dynamic, velocity in grid_points():
            rendered = self.render_note(source, pitch, velocity)
            notes.append(
                RenderedNote(pitch, dynamic, velocity, rendered.audio, rendered.sample_rate)
            )
        return notes

    def render_note(self, source: SourceRef, pitch: int, velocity: int) -> RenderedNote:
        import numpy as np

        if source.kind != "orphinst":
            raise ValueError("SamplerRenderer ne rend que des paquets orphinst")
        package = Path(source.path)
        model = Orphinst.load(package)
        zone = self._zone_for(model, pitch, velocity)
        if zone is None:
            return RenderedNote(
                pitch,
                "custom",
                velocity,
                np.zeros(int(SLOT_SECONDS * RENDER_SR), np.float32),
                RENDER_SR,
            )
        audio = self._play_zone(package, model, zone, pitch, velocity)
        return RenderedNote(pitch, "custom", velocity, audio, RENDER_SR)

    def _zone_for(self, model: Orphinst, pitch: int, velocity: int) -> Zone | None:
        for layer in model.layers:
            lo, hi = layer.velocity_range
            if not (lo <= velocity <= hi and layer.round_robin == 1):
                continue
            for zone in layer.zones:
                if zone.key_range[0] <= pitch <= zone.key_range[1]:
                    return zone
        # Repli : zone dont la plage clavier contient la hauteur, toute vélocité.
        for layer in model.layers:
            for zone in layer.zones:
                if zone.key_range[0] <= pitch <= zone.key_range[1]:
                    return zone
        return None

    def _play_zone(
        self, package: Path, model: Orphinst, zone: Zone, pitch: int, velocity: int
    ) -> np.ndarray[Any, Any]:
        import numpy as np
        import soundfile

        data, rate = soundfile.read(package / zone.sample, dtype="float32", always_2d=True)
        mono = data.mean(axis=1)

        length = int(SLOT_SECONDS * rate)
        if zone.loop.mode != "off" and zone.loop.end > zone.loop.start:
            head = mono[: zone.loop.end]
            body = mono[zone.loop.start : zone.loop.end]
            while len(head) < length and len(body) > 0:
                head = np.concatenate([head, body])
            mono = head[:length]
        else:
            mono = mono[:length]

        # Transposition par vitesse de lecture (comportement sampler classique).
        semitones = pitch - zone.root_key + zone.fine_tune_cents / 100.0
        ratio = 2.0 ** (semitones / 12.0)
        # Transposition fractionnaire par interpolation linéaire (déterministe).
        step = ratio * rate / RENDER_SR
        indices = np.arange(0, len(mono) - 1, step)
        resampled = np.interp(indices, np.arange(len(mono)), mono).astype(np.float32)

        gain = 10.0 ** (zone.gain_centi_db / 100.0 / 20.0) * (velocity / 127.0)
        resampled *= gain

        # Enveloppe attaque/relâchement (décroissance/sustain tenus par la note).
        attack = int(model.envelope.attack * RENDER_SR)
        release = int(model.envelope.release * RENDER_SR)
        target = int(SLOT_SECONDS * RENDER_SR)
        out = np.zeros(target, np.float32)
        keep = min(len(resampled), target)
        out[:keep] = resampled[:keep]
        if attack > 1:
            ramp = np.linspace(0.0, 1.0, min(attack, keep), dtype=np.float32)
            out[: len(ramp)] *= ramp
        note_end = min(int(NOTE_SECONDS * RENDER_SR), target)
        if release > 1:
            fade = np.linspace(1.0, 0.0, min(release, target - note_end or 1), dtype=np.float32)
            out[note_end : note_end + len(fade)] *= fade
            out[note_end + len(fade) :] = 0.0
        else:
            out[note_end:] = 0.0
        return out


def make_renderer(source: SourceRef) -> Renderer:
    """Choisit le moteur selon la provenance de l'instrument."""
    if source.kind == "sf2":
        return FluidSynthRenderer()
    return SamplerRenderer()
