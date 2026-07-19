"""Lecture d'un `.orph` et conversion en représentation canonique.

La représentation canonique est un dict/JSON au miroir du format TOML
(contracts/README.md), enums en valeurs numériques, champs optionnels absents
omis. Les lecteurs Python et TS doivent produire exactement la même structure
sur un même binaire : c'est le critère de sortie M0.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from orphee_contracts.gen import score_generated as sg

SCORE_FILE_IDENTIFIER = b"ORPH"


class ScoreFormatError(ValueError):
    """Fichier non conforme au format `.orph`."""


def load_score(source: bytes | Path) -> Any:
    """Charge un Score depuis un buffer ou un fichier, identifiant vérifié."""
    buf = source.read_bytes() if isinstance(source, Path) else source
    if len(buf) < 8 or buf[4:8] != SCORE_FILE_IDENTIFIER:
        raise ScoreFormatError("identifiant de fichier 'ORPH' absent")
    return sg.Score.GetRootAs(buf, 0)


def _decode(value: bytes | None) -> str | None:
    return value.decode("utf-8") if value is not None else None


def _set_if(target: dict[str, Any], key: str, value: str | None) -> None:
    if value is not None:
        target[key] = value


def score_to_canonical(source: bytes | Path) -> dict[str, Any]:
    """Représentation canonique complète d'un `.orph` (voir module docstring)."""
    score = load_score(source)

    out: dict[str, Any] = {
        "format_version": score.FormatVersion(),
        "ppq": score.Ppq(),
    }
    _set_if(out, "title", _decode(score.Title()))

    out["tempo"] = [
        {
            "tick": score.TempoMap(i).Tick(),
            "micros_per_quarter": score.TempoMap(i).MicrosPerQuarter(),
        }
        for i in range(score.TempoMapLength())
    ]
    out["time_signature"] = [
        {
            "tick": score.TimeSigMap(i).Tick(),
            "numerator": score.TimeSigMap(i).Numerator(),
            "denominator": score.TimeSigMap(i).Denominator(),
        }
        for i in range(score.TimeSigMapLength())
    ]
    out["key"] = [
        {
            "tick": score.KeyMap(i).Tick(),
            "tonic": score.KeyMap(i).Tonic(),
            "mode": score.KeyMap(i).Mode(),
        }
        for i in range(score.KeyMapLength())
    ]

    tracks: list[dict[str, Any]] = []
    for ti in range(score.TracksLength()):
        track = score.Tracks(ti)
        entry: dict[str, Any] = {"id": track.Id()}
        _set_if(entry, "name", _decode(track.Name()))
        entry["kind"] = track.Kind()

        instrument = track.InstrumentBinding()
        if instrument is not None:
            inst: dict[str, Any] = {}
            _set_if(inst, "id", _decode(instrument.Id()))
            inst["program"] = instrument.Program()
            inst["bank"] = instrument.Bank()
            entry["instrument"] = inst

        entry["notes"] = [
            {
                "tick": track.Notes(i).Tick(),
                "duration": track.Notes(i).Duration(),
                "pitch": track.Notes(i).Pitch(),
                "velocity": track.Notes(i).Velocity(),
                "channel": track.Notes(i).Channel(),
                "articulation": track.Notes(i).Articulation(),
                "raw_onset_us": track.Notes(i).RawOnsetUs(),
                "confidence": track.Notes(i).Confidence(),
            }
            for i in range(track.NotesLength())
        ]
        entry["controls"] = [
            {
                "tick": track.Controls(i).Tick(),
                "kind": track.Controls(i).Kind(),
                "number": track.Controls(i).Number(),
                "value": track.Controls(i).Value(),
            }
            for i in range(track.ControlsLength())
        ]
        tracks.append(entry)
    out["tracks"] = tracks

    out["chords"] = [
        {
            "tick": score.Chords(i).Tick(),
            "duration": score.Chords(i).Duration(),
            "root": score.Chords(i).Root(),
            "quality": score.Chords(i).Quality(),
            "bass": score.Chords(i).Bass(),
            "confidence": score.Chords(i).Confidence(),
        }
        for i in range(score.ChordsLength())
    ]

    markers: list[dict[str, Any]] = []
    for i in range(score.MarkersLength()):
        marker = score.Markers(i)
        m_entry: dict[str, Any] = {"tick": marker.Tick()}
        _set_if(m_entry, "label", _decode(marker.Label()))
        markers.append(m_entry)
    out["markers"] = markers

    provenance = score.Provenance()
    if provenance is not None:
        prov: dict[str, Any] = {}
        _set_if(prov, "generator", _decode(provenance.Generator()))
        _set_if(prov, "generator_version", _decode(provenance.GeneratorVersion()))
        _set_if(prov, "source_hash", _decode(provenance.SourceHash()))
        prov["created_unix"] = provenance.CreatedUnix()
        modules: list[dict[str, Any]] = []
        for i in range(provenance.ModulesLength()):
            module = provenance.Modules(i)
            mod_entry: dict[str, Any] = {}
            _set_if(mod_entry, "name", _decode(module.Name()))
            _set_if(mod_entry, "version", _decode(module.Version()))
            modules.append(mod_entry)
        prov["modules"] = modules
        out["provenance"] = prov

    return out
