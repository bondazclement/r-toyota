"""Tonalité et accords (SPEC §4.4) — déterministe et explicable.

- Tonalité : profils de Krumhansl–Schmuckler corrélés au chromagramme CQT
  pondéré par la durée.
- Accords : chroma CQT (36 bins/octave) synchronisé sur les beats (médiane),
  composante harmonique (HPSS), dictionnaire de 13 qualités × 12 racines + N,
  décodage Viterbi favorisant la stabilité et les mouvements diatoniques,
  inversions déduites de la ligne de basse transcrite (`C/E`).

`ChordRecognizer` est un Protocol : `autochord` (BTC) se branchera derrière la
même interface par configuration (SPEC §4.4).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, Protocol, runtime_checkable

if TYPE_CHECKING:
    import numpy as np

from orphee_transcribe.engines import NoteEvent
from orphee_transcribe.rhythm import PPQ, BeatAnalysis

PITCH_CLASS_NAMES = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")

# Qualités : mêmes noms et mêmes indices que l'enum ChordQuality de score.fbs.
QUALITY_NAMES = (
    "N",
    "maj",
    "min",
    "dim",
    "aug",
    "sus2",
    "sus4",
    "7",
    "maj7",
    "min7",
    "min7b5",
    "6",
    "min6",
    "add9",
)
QUALITY_INTERVALS: dict[str, tuple[int, ...]] = {
    "maj": (0, 4, 7),
    "min": (0, 3, 7),
    "dim": (0, 3, 6),
    "aug": (0, 4, 8),
    "sus2": (0, 2, 7),
    "sus4": (0, 5, 7),
    "7": (0, 4, 7, 10),
    "maj7": (0, 4, 7, 11),
    "min7": (0, 3, 7, 10),
    "min7b5": (0, 3, 6, 10),
    "6": (0, 4, 7, 9),
    "min6": (0, 3, 7, 9),
    "add9": (0, 2, 4, 7),
}
# Pondération SPEC §4.4 : fondamentale > quinte > tierce > extensions.
_DEGREE_WEIGHT = {0: 1.0, 7: 0.8, 3: 0.9, 4: 0.9}
_DEFAULT_WEIGHT = 0.6

# Profils de Krumhansl–Kessler (majeur / mineur).
_KK_MAJOR = (6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88)
_KK_MINOR = (6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17)

NO_CHORD_BASS = 255


@dataclass(frozen=True)
class KeyEstimate:
    tonic: int  # 0=C … 11=B
    mode: int  # 0=majeur, 1=mineur
    confidence: float

    @property
    def label(self) -> str:
        return f"{PITCH_CLASS_NAMES[self.tonic]} {'mineur' if self.mode else 'majeur'}"


@dataclass(frozen=True)
class ChordSegment:
    start_tick: int
    end_tick: int
    root: int  # 0-11 (0 si N)
    quality: str  # nom dans QUALITY_NAMES
    bass: int  # 0-11 ou NO_CHORD_BASS (pas d'inversion)
    confidence: float

    @property
    def label(self) -> str:
        return chord_label(self.root, self.quality, self.bass)


_LABEL_SUFFIX = {"maj": "", "min": "m", "min7": "m7", "min6": "m6", "min7b5": "m7b5"}


def chord_label(root: int, quality: str, bass: int = NO_CHORD_BASS) -> str:
    """Notation lettrée standard : `Em`, `Am7`, `G/B`, `Cmaj7` (SPEC §4.4)."""
    if quality == "N":
        return "N.C."
    name = f"{PITCH_CLASS_NAMES[root]}{_LABEL_SUFFIX.get(quality, quality)}"
    if bass != NO_CHORD_BASS and bass != root:
        name += f"/{PITCH_CLASS_NAMES[bass]}"
    return name


@runtime_checkable
class ChordRecognizer(Protocol):
    name: str
    version: str

    def recognize(
        self,
        pcm_path: Path,
        beats: BeatAnalysis,
        key: KeyEstimate,
        bass_events: list[NoteEvent] | None = None,
    ) -> list[ChordSegment]: ...


def estimate_key(pcm_path: Path) -> KeyEstimate:
    """Krumhansl–Schmuckler sur le chroma CQT moyen pondéré par la durée."""
    import librosa
    import numpy as np

    y, sr = librosa.load(pcm_path, sr=22050, mono=True)
    harmonic = librosa.effects.harmonic(y)
    chroma = librosa.feature.chroma_cqt(y=harmonic, sr=sr, bins_per_octave=36).mean(axis=1)

    best = (0.0, 0, 0)
    scores: list[float] = []
    for mode, profile in ((0, _KK_MAJOR), (1, _KK_MINOR)):
        prof = np.array(profile)
        for tonic in range(12):
            rotated = np.roll(prof, tonic)
            corr = float(np.corrcoef(chroma, rotated)[0, 1])
            scores.append(corr)
            if corr > best[0]:
                best = (corr, tonic, mode)
    ranked = sorted(scores, reverse=True)
    margin = ranked[0] - ranked[1] if len(ranked) > 1 else 0.0
    return KeyEstimate(tonic=best[1], mode=best[2], confidence=max(0.0, min(1.0, margin * 4)))


def _diatonic_classes(key: KeyEstimate) -> set[int]:
    steps = (0, 2, 4, 5, 7, 9, 11) if key.mode == 0 else (0, 2, 3, 5, 7, 8, 10)
    return {(key.tonic + s) % 12 for s in steps}


class TemplateHmmChordRecognizer:
    """Gabarits pondérés + Viterbi (implémentation par défaut, SPEC §4.4)."""

    name = "template-hmm"
    version = "2"

    SELF_TRANSITION = 0.5
    DIATONIC_BONUS = 1.4
    EMISSION_SHARPNESS = 10.0  # les similarités cosinus sont resserrées (~0,75-0,90)
    NO_CHORD_ENERGY = 0.04  # RMS de chroma sous lequel N devient probable
    NO_CHORD_FLOOR = 0.02  # émission de N quand le signal est présent

    # Prior d'Occam : les triades et septièmes usuelles sont plus probables que
    # les couleurs (sus/add/aug/dim) — sinon les gabarits sus, de norme plus
    # faible, gagnent systématiquement au cosinus.
    _QUALITY_PRIOR = {
        "maj": 1.0,
        "min": 1.0,
        "7": 0.9,
        "maj7": 0.9,
        "min7": 0.9,
        "6": 0.8,
        "min6": 0.8,
    }
    _RARE_PRIOR = 0.6  # dim, aug, sus2, sus4, min7b5, add9

    def _templates(self) -> tuple[list[tuple[int, str]], np.ndarray[Any, Any]]:
        import numpy as np

        states: list[tuple[int, str]] = [(0, "N")]
        rows = [np.full(12, 1.0 / 12.0)]
        for quality, intervals in QUALITY_INTERVALS.items():
            for root in range(12):
                template = np.zeros(12)
                for interval in intervals:
                    template[(root + interval) % 12] = _DEGREE_WEIGHT.get(interval, _DEFAULT_WEIGHT)
                rows.append(template / np.linalg.norm(template))
                states.append((root, quality))
        return states, np.stack(rows)

    def recognize(
        self,
        pcm_path: Path,
        beats: BeatAnalysis,
        key: KeyEstimate,
        bass_events: list[NoteEvent] | None = None,
    ) -> list[ChordSegment]:
        import librosa
        import numpy as np

        y, sr = librosa.load(pcm_path, sr=22050, mono=True)
        harmonic = librosa.effects.harmonic(y)
        chroma = librosa.feature.chroma_cqt(y=harmonic, sr=sr, bins_per_octave=36, hop_length=512)
        beat_frames = librosa.time_to_frames(beats.beat_times_s, sr=sr, hop_length=512)
        beat_frames = np.unique(np.clip(beat_frames, 0, chroma.shape[1] - 1))
        if len(beat_frames) < 2:
            return []
        # Chroma synchronisé beats (médiane par intervalle, SPEC §4.4).
        synced = librosa.util.sync(chroma, beat_frames, aggregate=np.median)
        energies = np.linalg.norm(synced, axis=0)
        norms = np.where(energies > 1e-9, energies, 1.0)
        observed = synced / norms

        states, templates = self._templates()
        n_states = len(states)
        n_frames = observed.shape[1]

        similarity = templates @ observed  # (états, trames) — similarité cosinus
        # Accentuation : les cosinus vivent dans ~[0,75 ; 0,90], l'exposant creuse
        # l'écart pour que Viterbi puisse payer les changements d'accord.
        emissions = np.power(np.maximum(similarity, 0.0), self.EMISSION_SHARPNESS)
        emissions[0, :] = np.where(
            energies < self.NO_CHORD_ENERGY, 0.9, self.NO_CHORD_FLOOR
        )  # N : silencieux ⇒ probable

        diatonic = _diatonic_classes(key)
        state_bonus = np.array(
            [
                1.0
                if quality == "N"
                else self._QUALITY_PRIOR.get(quality, self._RARE_PRIOR)
                * (self.DIATONIC_BONUS if root in diatonic else 1.0)
                for root, quality in states
            ]
        )
        emissions = np.maximum(emissions * state_bonus[:, None], 1e-6)

        # Viterbi en log : rester sur place est favorisé (stabilité).
        switch = (1.0 - self.SELF_TRANSITION) / (n_states - 1)
        log_stay = np.log(self.SELF_TRANSITION)
        log_switch = np.log(switch)
        log_em = np.log(emissions)

        delta = log_em[:, 0].copy()
        backpointers = np.zeros((n_states, n_frames), dtype=np.int32)
        for t in range(1, n_frames):
            best_prev = float(delta.max())
            argmax_prev = int(delta.argmax())
            stay = delta + log_stay
            jump = best_prev + log_switch
            delta = np.where(stay >= jump, stay, jump) + log_em[:, t]
            backpointers[:, t] = np.where(stay >= jump, np.arange(n_states), argmax_prev)

        path = np.zeros(n_frames, dtype=np.int32)
        path[-1] = int(delta.argmax())
        for t in range(n_frames - 2, -1, -1):
            path[t] = backpointers[path[t + 1], t + 1]

        return self._to_segments(path, states, emissions, bass_events or [], beats)

    def _to_segments(
        self,
        path: np.ndarray[Any, Any],
        states: list[tuple[int, str]],
        emissions: np.ndarray[Any, Any],
        bass_events: list[NoteEvent],
        beats: BeatAnalysis,
    ) -> list[ChordSegment]:
        import numpy as np

        segments: list[ChordSegment] = []
        start = 0
        n_frames = len(path)
        for t in range(1, n_frames + 1):
            if t < n_frames and path[t] == path[start]:
                continue
            state = int(path[start])
            root, quality = states[state]
            # Confiance relative : émission de l'état retenu / meilleure émission
            # de chaque trame (1,0 = l'accord dominait sans ambiguïté).
            best = emissions[:, start:t].max(axis=0)
            confidence = float((emissions[state, start:t] / np.maximum(best, 1e-12)).mean())
            start_tick, end_tick = start * PPQ, t * PPQ
            bass = NO_CHORD_BASS
            if quality != "N":
                bass = self._bass_for(
                    bass_events, beats, start, t, root, QUALITY_INTERVALS[quality]
                )
            segments.append(
                ChordSegment(
                    start_tick=start_tick,
                    end_tick=end_tick,
                    root=0 if quality == "N" else root,
                    quality=quality,
                    bass=bass,
                    confidence=max(0.0, min(1.0, confidence)),
                )
            )
            start = t
        return segments

    def _bass_for(
        self,
        bass_events: list[NoteEvent],
        beats: BeatAnalysis,
        beat_start: int,
        beat_end: int,
        root: int,
        intervals: tuple[int, ...],
    ) -> int:
        """Note de basse dominante du segment → inversion `C/E` (SPEC §4.4)."""
        times = beats.beat_times_s
        if beat_start >= len(times):
            return NO_CHORD_BASS
        t0 = times[beat_start]
        t1 = times[beat_end] if beat_end < len(times) else times[-1] + 10.0
        weights: dict[int, float] = {}
        for event in bass_events:
            overlap = min(event.onset_s + event.duration_s, t1) - max(event.onset_s, t0)
            if overlap > 0:
                pc = event.pitch % 12
                weights[pc] = weights.get(pc, 0.0) + overlap
        if not weights:
            return NO_CHORD_BASS
        bass_pc = max(weights, key=lambda pc: weights[pc])
        chord_tones = {(root + i) % 12 for i in intervals}
        if bass_pc in chord_tones and bass_pc != root:
            return bass_pc
        return NO_CHORD_BASS


def make_chord_recognizer(kind: str = "template-hmm") -> ChordRecognizer:
    """Fabrique configurée (`ORPHEE_CHORDS`) — `autochord` branchable ici."""
    if kind == "template-hmm":
        return TemplateHmmChordRecognizer()
    raise ValueError(f"reconnaisseur d'accords inconnu : {kind!r}")
