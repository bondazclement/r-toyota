"""Critères de sortie M2/M3 (SPEC §13) : F-mesure >= 0,70 ; accords >= 0,65.

Corpus déterministe : mélodies seedées rendues par FluidSynth (soundfont GM)
→ vérité terrain MIDI exacte, libre de droits, hermétique (PLAN WP2.0).
Métriques mir_eval (tolérance ±50 ms / ±50 cents, SPEC §9.1), consignées dans
benchmarks/metrics.json ; le seuil est bloquant.
"""

import json
import random
import shutil
import subprocess
from pathlib import Path

import pytest
from orphee_common.soundfont import find_soundfont

SOUNDFONT = find_soundfont() or Path("/usr/share/soundfonts/FluidR3_GM.sf2")
BENCH_DIR = Path(__file__).resolve().parents[1] / "benchmarks"
F_MEASURE_THRESHOLD = 0.70
TEMPO_TOLERANCE = 0.02  # ±2 % (SPEC §9.1), octaves métriques admises
CHORD_ACCURACY_THRESHOLD = 0.65  # exactitude pondérée par durée (SPEC §13, M3)

pytestmark = pytest.mark.skipif(
    shutil.which("fluidsynth") is None or not SOUNDFONT.is_file(),
    reason="fluidsynth/soundfont absents",
)

# (nom, programme GM, graine)
CLIPS = [("piano", 0, 42), ("guitar", 24, 7)]
SCALE = [60, 62, 64, 65, 67, 69, 71, 72]  # do majeur
TEMPO_BPM = 100.0


def _make_clip(program: int, seed: int, out_dir: Path) -> tuple[Path, list[tuple[float, int]]]:
    import pretty_midi

    rng = random.Random(seed)
    pm = pretty_midi.PrettyMIDI(initial_tempo=TEMPO_BPM)
    inst = pretty_midi.Instrument(program=program)
    beat = 60.0 / TEMPO_BPM
    truth: list[tuple[float, int]] = []
    t = 2 * beat
    while t < 10.0:
        pitch = rng.choice(SCALE) + rng.choice([-12, 0, 0, 12])
        duration = rng.choice([0.5, 0.5, 1.0]) * beat
        inst.notes.append(
            pretty_midi.Note(
                velocity=rng.randint(70, 100), pitch=pitch, start=t, end=t + duration * 0.9
            )
        )
        truth.append((t, pitch))
        t += duration
    pm.instruments.append(inst)
    midi_path = out_dir / f"clip-{program}-{seed}.mid"
    wav_path = out_dir / f"clip-{program}-{seed}.wav"
    pm.write(str(midi_path))
    subprocess.run(
        ["fluidsynth", "-ni", "-F", str(wav_path), "-r", "44100", str(SOUNDFONT), str(midi_path)],
        check=True,
        capture_output=True,
    )
    return wav_path, truth


def _f_measure(truth: list[tuple[float, int]], estimated: list[tuple[float, int]]) -> float:
    import mir_eval
    import numpy as np

    if not estimated:
        return 0.0
    ref = np.array([[s, s + 0.3] for s, _ in truth])
    ref_hz = 440.0 * 2 ** ((np.array([p for _, p in truth]) - 69) / 12)
    est = np.array([[s, s + 0.3] for s, _ in estimated])
    est_hz = 440.0 * 2 ** ((np.array([p for _, p in estimated]) - 69) / 12)
    _, _, f, _ = mir_eval.transcription.precision_recall_f1_overlap(
        ref, ref_hz, est, est_hz, onset_tolerance=0.05, pitch_tolerance=50.0, offset_ratio=None
    )
    return float(f)


def test_m2_exit_criterion(tmp_path: Path) -> None:
    from orphee_transcribe.engines import BasicPitchTranscriber, TranscriptionHints
    from orphee_transcribe.rhythm import LibrosaBeatTracker

    engine = BasicPitchTranscriber()
    metrics: dict[str, dict[str, float]] = {}
    for name, program, seed in CLIPS:
        wav_path, truth = _make_clip(program, seed, tmp_path)
        events = engine.transcribe(wav_path, TranscriptionHints())
        f = _f_measure(truth, [(e.onset_s, e.pitch) for e in events])

        tempo = LibrosaBeatTracker().track(wav_path).tempo_bpm
        # Justesse ±2 %, octaves métriques (×0,5 / ×2 / ×4) admises.
        tempo_ok = any(
            abs(tempo - TEMPO_BPM * k) / (TEMPO_BPM * k) <= TEMPO_TOLERANCE
            for k in (0.5, 1.0, 2.0, 4.0)
        )
        metrics[name] = {
            "onset_pitch_f": round(f, 4),
            "tempo_bpm": round(tempo, 2),
            "tempo_ok": float(tempo_ok),
        }
        assert f >= F_MEASURE_THRESHOLD, f"{name} : F={f:.3f} < {F_MEASURE_THRESHOLD}"
        assert tempo_ok, f"{name} : tempo {tempo:.1f} hors ±2 % de {TEMPO_BPM} (octaves admises)"

    BENCH_DIR.mkdir(exist_ok=True)
    metrics_path = BENCH_DIR / "metrics.json"
    merged = json.loads(metrics_path.read_text()) if metrics_path.exists() else {}
    merged.update(metrics)
    metrics_path.write_text(json.dumps(merged, indent=2) + "\n")


# Progression C - G - Am - F ×2, un accord par mesure 4/4 à 120 BPM.
PROGRESSION: list[tuple[int, str]] = [(0, "maj"), (7, "maj"), (9, "min"), (5, "maj")] * 2
SECONDS_PER_CHORD = 2.0


def _make_progression_clip(out_dir: Path) -> Path:
    import pretty_midi

    pm = pretty_midi.PrettyMIDI(initial_tempo=120.0)
    piano = pretty_midi.Instrument(program=0)
    for index, (root, quality) in enumerate(PROGRESSION):
        third = 3 if quality == "min" else 4
        pitches = [36 + root, 60 + root, 60 + root + third, 60 + root + 7]
        # Ré-articulé à chaque temps : donne des attaques nettes au beat tracker.
        for beat in range(4):
            start = index * SECONDS_PER_CHORD + beat * 0.5
            for pitch in pitches:
                piano.notes.append(
                    pretty_midi.Note(velocity=90, pitch=pitch, start=start, end=start + 0.45)
                )
    pm.instruments.append(piano)
    midi_path = out_dir / "progression.mid"
    wav_path = out_dir / "progression.wav"
    pm.write(str(midi_path))
    subprocess.run(
        ["fluidsynth", "-ni", "-F", str(wav_path), "-r", "44100", str(SOUNDFONT), str(midi_path)],
        check=True,
        capture_output=True,
    )
    return wav_path


def _family(quality: str) -> str:
    return "min" if quality.startswith("min") or quality == "dim" else "maj"


def test_m3_chords_criterion(tmp_path: Path) -> None:
    """Critère M3 (SPEC §13) : tonalité juste et exactitude d'accords >= 0,65.

    Exactitude pondérée par durée : fondamentale ET famille (majeur/mineur)
    correctes sur chaque temps, rapportées à la durée totale évaluée.
    """
    from orphee_transcribe.rhythm import PPQ, LibrosaBeatTracker
    from orphee_transcribe.tonal import estimate_key, make_chord_recognizer

    wav_path = _make_progression_clip(tmp_path)
    key = estimate_key(wav_path)
    assert (key.tonic, key.mode) == (0, 0), f"tonalité {key.label} != C majeur"

    beats = LibrosaBeatTracker().track(wav_path)
    chords = make_chord_recognizer().recognize(wav_path, beats, key)
    assert chords, "aucun accord reconnu"

    times = beats.beat_times_s
    total = correct = 0.0
    for segment in chords:
        first_beat = segment.start_tick // PPQ
        last_beat = min(segment.end_tick // PPQ, len(times) - 1)
        for beat in range(first_beat, last_beat):
            duration = times[beat + 1] - times[beat]
            middle = (times[beat] + times[beat + 1]) / 2
            index = int(middle // SECONDS_PER_CHORD)
            if not 0 <= index < len(PROGRESSION):
                continue
            truth_root, truth_quality = PROGRESSION[index]
            total += duration
            if (
                segment.quality != "N"
                and segment.root == truth_root
                and _family(segment.quality) == _family(truth_quality)
            ):
                correct += duration
    accuracy = correct / total if total else 0.0

    BENCH_DIR.mkdir(exist_ok=True)
    metrics_path = BENCH_DIR / "metrics.json"
    merged = json.loads(metrics_path.read_text()) if metrics_path.exists() else {}
    merged["chords"] = {
        "weighted_accuracy": round(accuracy, 4),
        "key": key.label,
        "key_confidence": round(key.confidence, 3),
    }
    metrics_path.write_text(json.dumps(merged, indent=2) + "\n")

    assert accuracy >= CHORD_ACCURACY_THRESHOLD, (
        f"exactitude accords {accuracy:.3f} < {CHORD_ACCURACY_THRESHOLD}"
    )
