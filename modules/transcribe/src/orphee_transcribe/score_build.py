"""Construction de la partition : `.orph` (FlatBuffers), MusicXML, MIDI, JSON.

Le `.orph` est écrit avec le builder Python des contrats (mêmes octets relus
par les trois lecteurs canoniques) ; MusicXML et MIDI passent par music21
(SPEC §4.7). Depuis M3, la grille d'accords (SPEC §4.4) et la tonalité sont
écrites dans le `.orph` (structs ChordEvent, key_map) et les symboles
d'accords dans le MusicXML. `rebuild_with_chords` refabrique les quatre
sorties depuis un `.orph` existant + une grille corrigée (éditeur M3-2.3),
sans perdre les timings bruts.
"""

from __future__ import annotations

import json
from dataclasses import dataclass

import flatbuffers
from orphee_contracts import SCORE_FILE_IDENTIFIER, score_to_canonical
from orphee_contracts.gen import score_generated as sg

from orphee_transcribe.quantize import QuantizedNote
from orphee_transcribe.rhythm import PPQ, TempoMap
from orphee_transcribe.separate import StemName
from orphee_transcribe.tonal import (
    NO_CHORD_BASS,
    QUALITY_NAMES,
    ChordSegment,
    KeyEstimate,
    chord_label,
)

TRACK_KIND_PITCHED = 0
TRACK_KIND_PERCUSSION = 1


@dataclass(frozen=True)
class ScoreTrack:
    stem: StemName
    notes: list[QuantizedNote]


@dataclass(frozen=True)
class BuiltScore:
    orph: bytes
    musicxml: bytes
    midi: bytes
    json_summary: bytes
    tempo_bpm: float
    note_count: int


def build_score(
    tracks: list[ScoreTrack],
    tempo_map: TempoMap,
    tempo_bpm: float,
    title: str,
    chords: list[ChordSegment] | None = None,
    key: KeyEstimate | None = None,
) -> BuiltScore:
    return _build(tracks, tempo_map.tempo_points(), tempo_bpm, title, chords or [], key)


def rebuild_with_chords(orph_bytes: bytes, chords: list[ChordSegment]) -> BuiltScore:
    """Refabrique les quatre sorties depuis un `.orph` + une grille corrigée."""
    canonical = score_to_canonical(orph_bytes)
    tracks = [
        ScoreTrack(
            stem=track.get("name", "other"),
            notes=[
                QuantizedNote(
                    tick=n["tick"],
                    duration=n["duration"],
                    pitch=n["pitch"],
                    velocity=n["velocity"],
                    raw_onset_us=n["raw_onset_us"],
                    confidence=n["confidence"],
                )
                for n in track["notes"]
            ],
        )
        for track in canonical["tracks"]
    ]
    points = [(p["tick"], p["micros_per_quarter"]) for p in canonical["tempo"]]
    tempo_bpm = 60_000_000 / points[0][1] if points else 120.0
    key = None
    if canonical.get("key"):
        first = canonical["key"][0]
        key = KeyEstimate(tonic=first["tonic"], mode=first["mode"], confidence=1.0)
    return _build(tracks, points, tempo_bpm, canonical.get("title", ""), chords, key)


def _build(
    tracks: list[ScoreTrack],
    tempo_points: list[tuple[int, int]],
    tempo_bpm: float,
    title: str,
    chords: list[ChordSegment],
    key: KeyEstimate | None,
) -> BuiltScore:
    chords = sorted(chords, key=lambda c: c.start_tick)
    orph = _build_orph(tracks, tempo_points, title, chords, key)
    musicxml, midi = _build_music21(tracks, tempo_bpm, title, chords)
    summary: dict[str, object] = {
        "ppq": PPQ,
        "tempo_bpm": round(tempo_bpm, 2),
        "tracks": [
            {
                "stem": track.stem,
                "notes": [
                    {
                        "tick": n.tick,
                        "duration": n.duration,
                        "pitch": n.pitch,
                        "velocity": n.velocity,
                    }
                    for n in track.notes
                ],
            }
            for track in tracks
        ],
        "chords": [
            {
                "start_tick": c.start_tick,
                "end_tick": c.end_tick,
                "root": c.root,
                "quality": c.quality,
                "bass": None if c.bass == NO_CHORD_BASS else c.bass,
                "confidence": round(c.confidence, 3),
                "label": c.label,
            }
            for c in chords
        ],
    }
    if key is not None:
        summary["key"] = {
            "tonic": key.tonic,
            "mode": key.mode,
            "label": key.label,
            "confidence": round(key.confidence, 3),
        }
    return BuiltScore(
        orph=orph,
        musicxml=musicxml,
        midi=midi,
        json_summary=json.dumps(summary, separators=(",", ":")).encode(),
        tempo_bpm=tempo_bpm,
        note_count=sum(len(t.notes) for t in tracks),
    )


def _build_orph(
    tracks: list[ScoreTrack],
    tempo_points: list[tuple[int, int]],
    title: str,
    chords: list[ChordSegment],
    key: KeyEstimate | None,
) -> bytes:
    builder = flatbuffers.Builder(4096)
    title_ref = builder.CreateString(title)
    generator = builder.CreateString("orphee.transcribe")
    generator_version = builder.CreateString("0.1.0")

    track_refs = []
    for index, track in enumerate(tracks):
        name = builder.CreateString(track.stem)
        channel = 9 if track.stem == "drums" else index % 9

        sg.TrackStartNotesVector(builder, len(track.notes))
        for note in reversed(track.notes):
            sg.CreateNote(
                builder,
                note.tick,
                note.duration,
                note.pitch,
                note.velocity,
                channel,
                0,
                note.raw_onset_us,
                note.confidence,
            )
        notes_ref = builder.EndVector()

        sg.TrackStart(builder)
        sg.TrackAddId(builder, index)
        sg.TrackAddName(builder, name)
        sg.TrackAddKind(
            builder,
            TRACK_KIND_PERCUSSION if track.stem == "drums" else TRACK_KIND_PITCHED,
        )
        sg.TrackAddNotes(builder, notes_ref)
        track_refs.append(sg.TrackEnd(builder))

    sg.ScoreStartTracksVector(builder, len(track_refs))
    for ref in reversed(track_refs):
        builder.PrependUOffsetTRelative(ref)
    tracks_ref = builder.EndVector()

    sg.ScoreStartTempoMapVector(builder, len(tempo_points))
    for tick, mpq in reversed(tempo_points):
        sg.CreateTempoPoint(builder, tick, mpq)
    tempo_ref = builder.EndVector()

    chords_ref = None
    if chords:
        sg.ScoreStartChordsVector(builder, len(chords))
        for c in reversed(chords):
            sg.CreateChordEvent(
                builder,
                c.start_tick,
                max(1, c.end_tick - c.start_tick),
                c.root,
                QUALITY_NAMES.index(c.quality),
                c.bass,
                max(0, min(255, round(c.confidence * 255))),
            )
        chords_ref = builder.EndVector()

    key_ref = None
    if key is not None:
        sg.ScoreStartKeyMapVector(builder, 1)
        sg.CreateKeyPoint(builder, 0, key.tonic, key.mode)
        key_ref = builder.EndVector()

    sg.ProvenanceStart(builder)
    sg.ProvenanceAddGenerator(builder, generator)
    sg.ProvenanceAddGeneratorVersion(builder, generator_version)
    provenance_ref = sg.ProvenanceEnd(builder)

    sg.ScoreStart(builder)
    sg.ScoreAddFormatVersion(builder, 1)
    sg.ScoreAddPpq(builder, PPQ)
    sg.ScoreAddTitle(builder, title_ref)
    sg.ScoreAddTempoMap(builder, tempo_ref)
    if key_ref is not None:
        sg.ScoreAddKeyMap(builder, key_ref)
    sg.ScoreAddTracks(builder, tracks_ref)
    if chords_ref is not None:
        sg.ScoreAddChords(builder, chords_ref)
    sg.ScoreAddProvenance(builder, provenance_ref)
    builder.Finish(sg.ScoreEnd(builder), file_identifier=SCORE_FILE_IDENTIFIER)
    return bytes(builder.Output())


def _build_music21(
    tracks: list[ScoreTrack],
    tempo_bpm: float,
    title: str,
    chords: list[ChordSegment],
) -> tuple[bytes, bytes]:
    import tempfile
    from fractions import Fraction
    from pathlib import Path

    from music21 import clef, harmony, instrument, metadata, meter, note, stream, tempo

    score = stream.Score()
    score.metadata = metadata.Metadata(title=title)

    for track_index, track in enumerate(tracks):
        part = stream.Part(id=track.stem)
        part.partName = track.stem
        if track.stem == "drums":
            part.insert(0, clef.PercussionClef())
            part.insert(0, instrument.Percussion())
        part.insert(0, meter.TimeSignature("4/4"))
        part.insert(0, tempo.MetronomeMark(number=round(tempo_bpm, 1)))
        if track_index == 0:
            # Symboles d'accords sur la première portée (SPEC §4.4).
            for c in chords:
                if c.quality == "N":
                    continue
                try:
                    figure = (
                        c.label.replace("m", "min", 1) if c.quality.startswith("min") else c.label
                    )
                    symbol = harmony.ChordSymbol(figure)
                    part.insert(Fraction(c.start_tick, PPQ), symbol)
                except Exception:  # noqa: BLE001 — un symbole exotique ne casse pas l'export
                    continue
        for quantized in track.notes:
            n = note.Note(quantized.pitch)
            # Fraction exacte (les ticks sont des multiples de PPQ/4 ou PPQ/3) :
            # évite les fragments infimes au découpage en mesures ("2048th").
            n.quarterLength = max(Fraction(1, 4), Fraction(quantized.duration, PPQ))
            n.volume.velocity = quantized.velocity
            part.insert(Fraction(quantized.tick, PPQ), n)
        score.insert(0, part)

    with tempfile.TemporaryDirectory() as tmp:
        xml_path = Path(tmp) / "score.musicxml"
        midi_path = Path(tmp) / "score.mid"
        score.write("musicxml", fp=str(xml_path))
        score.write("midi", fp=str(midi_path))
        return xml_path.read_bytes(), midi_path.read_bytes()


__all__ = [
    "BuiltScore",
    "ScoreTrack",
    "build_score",
    "chord_label",
    "rebuild_with_chords",
]
