"""Construction de la partition : `.orph` (FlatBuffers), MusicXML, MIDI, JSON.

Le `.orph` est écrit avec le builder Python des contrats (mêmes octets relus
par les trois lecteurs canoniques) ; MusicXML et MIDI passent par music21
(SPEC §4.7 : music21 est le modèle de partition côté serveur, avec
orthographe des altérations selon la tonalité et portée de percussion).
"""

from __future__ import annotations

import json
from dataclasses import dataclass

import flatbuffers
from orphee_contracts import SCORE_FILE_IDENTIFIER
from orphee_contracts.gen import score_generated as sg

from orphee_transcribe.quantize import QuantizedNote
from orphee_transcribe.rhythm import PPQ, TempoMap
from orphee_transcribe.separate import StemName

TRACK_KIND_PITCHED = 0
TRACK_KIND_PERCUSSION = 1

_STEM_PROGRAM: dict[StemName, int] = {
    "piano": 0,
    "guitar": 24,
    "bass": 33,
    "vocals": 52,
    "other": 48,
    "drums": 0,
}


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
    tracks: list[ScoreTrack], tempo_map: TempoMap, tempo_bpm: float, title: str
) -> BuiltScore:
    orph = _build_orph(tracks, tempo_map, title)
    musicxml, midi = _build_music21(tracks, tempo_bpm, title)
    summary = {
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
    }
    return BuiltScore(
        orph=orph,
        musicxml=musicxml,
        midi=midi,
        json_summary=json.dumps(summary, separators=(",", ":")).encode(),
        tempo_bpm=tempo_bpm,
        note_count=sum(len(t.notes) for t in tracks),
    )


def _build_orph(tracks: list[ScoreTrack], tempo_map: TempoMap, title: str) -> bytes:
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

    points = tempo_map.tempo_points()
    sg.ScoreStartTempoMapVector(builder, len(points))
    for tick, mpq in reversed(points):
        sg.CreateTempoPoint(builder, tick, mpq)
    tempo_ref = builder.EndVector()

    sg.ProvenanceStart(builder)
    sg.ProvenanceAddGenerator(builder, generator)
    sg.ProvenanceAddGeneratorVersion(builder, generator_version)
    provenance_ref = sg.ProvenanceEnd(builder)

    sg.ScoreStart(builder)
    sg.ScoreAddFormatVersion(builder, 1)
    sg.ScoreAddPpq(builder, PPQ)
    sg.ScoreAddTitle(builder, title_ref)
    sg.ScoreAddTempoMap(builder, tempo_ref)
    sg.ScoreAddTracks(builder, tracks_ref)
    sg.ScoreAddProvenance(builder, provenance_ref)
    builder.Finish(sg.ScoreEnd(builder), file_identifier=SCORE_FILE_IDENTIFIER)
    return bytes(builder.Output())


def _build_music21(tracks: list[ScoreTrack], tempo_bpm: float, title: str) -> tuple[bytes, bytes]:
    import tempfile
    from fractions import Fraction
    from pathlib import Path

    from music21 import clef, instrument, metadata, meter, note, stream, tempo

    score = stream.Score()
    score.metadata = metadata.Metadata(title=title)

    for track in tracks:
        part = stream.Part(id=track.stem)
        part.partName = track.stem
        if track.stem == "drums":
            part.insert(0, clef.PercussionClef())
            part.insert(0, instrument.Percussion())
        part.insert(0, meter.TimeSignature("4/4"))
        part.insert(0, tempo.MetronomeMark(number=round(tempo_bpm, 1)))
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
