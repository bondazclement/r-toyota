"""Import d'un dossier d'échantillons bruts → `.orphinst` (SPEC §7.2).

Chaque WAV/FLAC/AIFF du dossier est analysé : hauteur fondamentale par `pyin`
(médiane des trames voisées). Les zones sont mappées automatiquement : chaque
échantillon couvre le clavier jusqu'à mi-chemin de ses voisins détectés.
Les fichiers sans hauteur fiable sont rapportés (non mappés).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from orph_inst.model import InstrumentMeta, Layer, Orphinst, Zone

_EXTENSIONS = {".wav", ".flac", ".aiff", ".aif", ".ogg"}


@dataclass(frozen=True)
class FolderImportResult:
    model: Orphinst
    unpitched: list[str]  # fichiers sans hauteur détectable


def detect_pitch(path: Path) -> int | None:
    """Note MIDI médiane des trames voisées (`pyin`), ou None si non fiable."""
    import librosa
    import numpy as np

    y, sr = librosa.load(path, sr=22050, mono=True, duration=5.0)
    if len(y) < sr // 10:
        return None
    f0, voiced, _ = librosa.pyin(
        y, fmin=float(librosa.note_to_hz("A0")), fmax=float(librosa.note_to_hz("C8")), sr=sr
    )
    valid = f0[voiced & np.isfinite(f0)]
    if len(valid) < 5 or len(valid) < 0.4 * len(f0):
        return None
    midis = librosa.hz_to_midi(valid)
    q1, midi, q3 = (float(q) for q in np.percentile(midis, (25, 50, 75)))
    if q3 - q1 > 1.0:  # hauteur instable (bruit, percussion) → non mappable
        return None
    if not 21 <= midi <= 108:
        return None
    return round(midi)


def import_folder(
    folder: Path,
    instrument_id: str,
    name: str,
    family: str,
    license_name: str,
) -> FolderImportResult:
    """Construit le `.orphinst` du dossier (le dossier EST le paquet)."""
    candidates = sorted(
        p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in _EXTENSIONS
    )
    if not candidates:
        raise ValueError(f"aucun échantillon audio dans {folder}")

    detected: list[tuple[int, str]] = []
    unpitched: list[str] = []
    for path in candidates:
        midi = detect_pitch(path)
        if midi is None:
            unpitched.append(path.name)
        else:
            detected.append((midi, path.name))
    if not detected:
        raise ValueError("aucune hauteur détectée : le dossier n'est pas mappable")

    detected.sort()
    zones: list[Zone] = []
    for index, (midi, filename) in enumerate(detected):
        low = 0 if index == 0 else (detected[index - 1][0] + midi) // 2 + 1
        high = 127 if index == len(detected) - 1 else (midi + detected[index + 1][0]) // 2
        zones.append(Zone(key_range=(low, high), root_key=midi, sample=filename))

    model = Orphinst(
        instrument=InstrumentMeta(id=instrument_id, name=name, family=family, license=license_name),
        layers=[Layer(velocity_range=(0, 127), zones=zones)],
    )
    (folder / "instrument.orphinst.toml").write_bytes(model.to_toml_bytes())
    return FolderImportResult(model=model, unpitched=unpitched)
