"""Transcription routée par type de stem (SPEC §4.6).

Interface commune `Transcriber.transcribe(audio, hints) -> NoteEvent[]` ;
tous les moteurs sont enfichables :

| stem            | moteur M2                          | repli SPEC        |
|-----------------|------------------------------------|-------------------|
| piano/guitar/other | basic-pitch (Apache-2.0, ONNX)  | —                 |
| bass/vocals     | pYIN (librosa, monophonique)       | CREPE en M2+      |
| drums           | onsets + classifieur spectral maison | modèle ADT futur |
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol, runtime_checkable

from orphee_transcribe.rhythm import BeatAnalysis
from orphee_transcribe.separate import StemName


@dataclass(frozen=True)
class NoteEvent:
    onset_s: float
    duration_s: float
    pitch: int  # MIDI 0-127
    velocity: int  # 1-127
    confidence: float  # 0-1


@dataclass(frozen=True)
class TranscriptionHints:
    beats: BeatAnalysis | None = None


@runtime_checkable
class Transcriber(Protocol):
    name: str
    version: str

    def transcribe(self, audio_path: Path, hints: TranscriptionHints) -> list[NoteEvent]: ...


class BasicPitchTranscriber:
    """basic-pitch (Spotify, ICASSP 2022) via onnxruntime — polyphonique."""

    name = "basic-pitch"
    version = "0.4.0"

    def transcribe(self, audio_path: Path, hints: TranscriptionHints) -> list[NoteEvent]:
        from basic_pitch.inference import predict

        _, midi_data, _ = predict(str(audio_path))
        events = [
            NoteEvent(
                onset_s=float(note.start),
                duration_s=max(0.03, float(note.end - note.start)),
                pitch=int(note.pitch),
                velocity=max(1, min(127, int(note.velocity))),
                confidence=0.8,
            )
            for instrument in midi_data.instruments
            for note in instrument.notes
        ]
        return sorted(events, key=lambda e: (e.onset_s, e.pitch))


class PyinTranscriber:
    """pYIN (librosa) : contour f0 monophonique → segmentation en notes."""

    name = "pyin"
    version = "1"

    def transcribe(self, audio_path: Path, hints: TranscriptionHints) -> list[NoteEvent]:
        import librosa
        import numpy as np

        y, sr = librosa.load(audio_path, sr=22050, mono=True)
        f0, voiced, probs = librosa.pyin(
            y, fmin=float(librosa.note_to_hz("C1")), fmax=float(librosa.note_to_hz("C6")), sr=sr
        )
        hop_s = 512 / sr
        rms = librosa.feature.rms(y=y, frame_length=2048, hop_length=512)[0]

        events: list[NoteEvent] = []
        current: list[tuple[int, float, float]] = []  # (frame, midi, prob)

        def flush() -> None:
            if len(current) < 3:  # < ~70 ms : bruit de segmentation
                current.clear()
                return
            frames = [frame for frame, _, _ in current]
            midis = np.array([midi for _, midi, _ in current])
            pitch = int(round(float(np.median(midis))))
            onset = frames[0] * hop_s
            duration = (frames[-1] - frames[0] + 1) * hop_s
            level = float(np.max(rms[frames[0] : frames[-1] + 1])) if len(rms) else 0.1
            velocity = max(1, min(127, int(30 + 300 * level)))
            confidence = float(np.mean([prob for _, _, prob in current]))
            events.append(NoteEvent(onset, duration, pitch, velocity, confidence))
            current.clear()

        for frame, (hz, is_voiced, prob) in enumerate(zip(f0, voiced, probs, strict=True)):
            if not is_voiced or np.isnan(hz):
                flush()
                continue
            midi = float(librosa.hz_to_midi(hz))
            if current and abs(midi - current[-1][1]) > 0.6:
                flush()
            current.append((frame, midi, float(prob)))
        flush()
        return events


# Mapping General MIDI percussion (SPEC §4.6).
_GM_KICK, _GM_SNARE, _GM_HAT = 36, 38, 42


class DrumsTranscriber:
    """Onsets (spectral flux) + classifieur spectral déterministe kick/snare/hat.

    Premier étage « maison » de la SPEC §4.6 ; le classifieur entraîné
    (GradientBoosting sur échantillons libres) le remplacera derrière la même
    interface quand le corpus percussif sera constitué.
    """

    name = "drums-heuristic"
    version = "1"

    def transcribe(self, audio_path: Path, hints: TranscriptionHints) -> list[NoteEvent]:
        import librosa
        import numpy as np

        y, sr = librosa.load(audio_path, sr=22050, mono=True)
        onset_frames = librosa.onset.onset_detect(y=y, sr=sr, hop_length=512, backtrack=True)
        onset_times = librosa.frames_to_time(onset_frames, sr=sr, hop_length=512)
        spec = np.abs(librosa.stft(y, n_fft=2048, hop_length=512))
        freqs = librosa.fft_frequencies(sr=sr, n_fft=2048)
        low = freqs < 120
        mid = (freqs >= 120) & (freqs < 2000)
        high = freqs >= 5000

        events: list[NoteEvent] = []
        for frame, onset in zip(onset_frames, onset_times, strict=True):
            window = spec[:, frame : frame + 4]
            if window.size == 0:
                continue
            energy = window.mean(axis=1)
            total = float(energy.sum()) or 1.0
            ratios = (
                float(energy[low].sum()) / total,
                float(energy[mid].sum()) / total,
                float(energy[high].sum()) / total,
            )
            if ratios[0] > 0.35:
                pitch = _GM_KICK
            elif ratios[2] > 0.4:
                pitch = _GM_HAT
            else:
                pitch = _GM_SNARE
            velocity = max(1, min(127, int(40 + 400 * float(window.max()) / (spec.max() or 1))))
            events.append(NoteEvent(float(onset), 0.1, pitch, velocity, 0.6))
        return events


_ROUTES: dict[StemName, type] = {
    "piano": BasicPitchTranscriber,
    "guitar": BasicPitchTranscriber,
    "other": BasicPitchTranscriber,
    "bass": PyinTranscriber,
    "vocals": PyinTranscriber,
    "drums": DrumsTranscriber,
}


def transcriber_for(stem: StemName) -> Transcriber:
    """Routeur stem → moteur (SPEC §4.6), tous enfichables."""
    return _ROUTES[stem]()  # type: ignore[no-any-return]
