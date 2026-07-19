"""Round-trip Python des contrats `.orph` (M0-5.4, critère de sortie M0).

- Les binaires commités de contracts/fixtures (produits par orph-compile) sont
  lus et comparés aux goldens canoniques commités — le job CI `m0-roundtrip`
  garantit par ailleurs la fraîcheur des binaires vis-à-vis des TOML.
- Un score écrit en pur Python (builder flatbuffers) est relu à l'identique.
"""

import json
from pathlib import Path

import flatbuffers
import pytest
from orphee_contracts import SCORE_FILE_IDENTIFIER, score_to_canonical
from orphee_contracts.gen import score_generated as sg
from orphee_contracts.score import ScoreFormatError

FIXTURES = Path(__file__).resolve().parents[3] / "contracts" / "fixtures"


@pytest.mark.parametrize("name", ["minimal", "full"])
def test_fixture_matches_golden(name: str) -> None:
    canonical = score_to_canonical(FIXTURES / f"{name}.orph")
    golden = json.loads((FIXTURES / f"{name}.expected.json").read_text(encoding="utf-8"))
    assert canonical == golden


def test_full_fixture_semantics() -> None:
    """Points de contrôle métier sur la fixture complète."""
    canonical = score_to_canonical(FIXTURES / "full.orph")
    assert canonical["ppq"] == 960
    # bpm = 120.0 converti en 500000 µs/noire.
    assert canonical["tempo"][2]["micros_per_quarter"] == 500000
    # G/B : root 7, bass 11 ; N : bass 255.
    assert (canonical["chords"][1]["root"], canonical["chords"][1]["bass"]) == (7, 11)
    assert canonical["chords"][3]["bass"] == 255
    # Le timing brut pré-quantification est préservé (SPEC §4.7).
    assert canonical["tracks"][0]["notes"][2]["raw_onset_us"] == 1013700
    # Batterie sur canal 9, piste percussion.
    drums = canonical["tracks"][2]
    assert drums["kind"] == 1
    assert drums["notes"][0]["channel"] == 9


def test_rejects_wrong_identifier() -> None:
    with pytest.raises(ScoreFormatError):
        score_to_canonical(b"\x00\x00\x00\x00XXXXreste")


def test_python_writer_roundtrip() -> None:
    """Un `.orph` écrit avec le builder Python est relu à l'identique."""
    builder = flatbuffers.Builder(256)

    title = builder.CreateString("Écrit en Python")
    name = builder.CreateString("Basse")

    sg.TrackStartNotesVector(builder, 2)
    # Les vecteurs flatbuffers se remplissent à l'envers.
    sg.CreateNote(builder, 960, 480, 43, 90, 1, 0, 1000500, 200)
    sg.CreateNote(builder, 0, 480, 36, 100, 1, 0, 0, 255)
    notes = builder.EndVector()

    sg.TrackStart(builder)
    sg.TrackAddId(builder, 7)
    sg.TrackAddName(builder, name)
    sg.TrackAddKind(builder, 0)
    sg.TrackAddNotes(builder, notes)
    track = sg.TrackEnd(builder)

    sg.ScoreStartTracksVector(builder, 1)
    builder.PrependUOffsetTRelative(track)
    tracks = builder.EndVector()

    sg.ScoreStartTempoMapVector(builder, 1)
    sg.CreateTempoPoint(builder, 0, 500000)
    tempo = builder.EndVector()

    sg.ScoreStart(builder)
    sg.ScoreAddFormatVersion(builder, 1)
    sg.ScoreAddPpq(builder, 960)
    sg.ScoreAddTitle(builder, title)
    sg.ScoreAddTempoMap(builder, tempo)
    sg.ScoreAddTracks(builder, tracks)
    score = sg.ScoreEnd(builder)

    builder.Finish(score, file_identifier=SCORE_FILE_IDENTIFIER)
    buf = bytes(builder.Output())

    canonical = score_to_canonical(buf)
    assert canonical["title"] == "Écrit en Python"
    assert canonical["tempo"] == [{"tick": 0, "micros_per_quarter": 500000}]
    track_out = canonical["tracks"][0]
    assert track_out["id"] == 7
    assert track_out["notes"][0] == {
        "tick": 0,
        "duration": 480,
        "pitch": 36,
        "velocity": 100,
        "channel": 1,
        "articulation": 0,
        "raw_onset_us": 0,
        "confidence": 255,
    }
    assert track_out["notes"][1]["raw_onset_us"] == 1000500
