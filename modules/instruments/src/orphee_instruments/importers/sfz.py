"""Import SFZ → `.orphinst` (SPEC §7.2) — parseur maison, opcodes courants.

Sous-ensemble supporté (couvre Salamander, VSCO, Karoryfer pour l'essentiel) :
sections `<control> <global> <master> <group> <region>` avec héritage,
`default_path`, `sample`, `key`/`lokey`/`hikey`/`pitch_keycenter`,
`lovel`/`hivel`, `loop_start`/`loop_end`/`loop_mode`, `seq_position`
(round-robin), `tune`, `volume`, `ampeg_attack/decay/sustain/release`.
Les opcodes inconnus sont ignorés (et comptés, pour diagnostic).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from orph_inst.model import Envelope, InstrumentMeta, Layer, Loop, Orphinst, Zone

_NOTE_RE = re.compile(r"^([a-gA-G])(#|b)?(-?\d+)$")
_NOTE_OFFSETS = {"c": 0, "d": 2, "e": 4, "f": 5, "g": 7, "a": 9, "b": 11}
_HEADER_RE = re.compile(r"<(control|global|master|group|region|curve|effect)>")
_OPCODE_START_RE = re.compile(r"([a-zA-Z0-9_]+)=")


def _note_to_midi(text: str) -> int:
    match = _NOTE_RE.match(text.strip())
    if not match:
        return int(text)
    letter, accidental, octave = match.groups()
    value = _NOTE_OFFSETS[letter.lower()] + (12 * (int(octave) + 1))
    if accidental == "#":
        value += 1
    elif accidental == "b":
        value -= 1
    return value


@dataclass
class SfzParseResult:
    regions: list[dict[str, str]]
    default_path: str
    unknown_opcodes: set[str] = field(default_factory=set)


_KNOWN = {
    "sample",
    "key",
    "lokey",
    "hikey",
    "pitch_keycenter",
    "lovel",
    "hivel",
    "loop_start",
    "loop_end",
    "loopstart",
    "loopend",
    "loop_mode",
    "seq_position",
    "seq_length",
    "tune",
    "volume",
    "ampeg_attack",
    "ampeg_decay",
    "ampeg_sustain",
    "ampeg_release",
    "default_path",
}


def parse_sfz(text: str) -> SfzParseResult:
    """Aplati le SFZ en régions avec héritage global→master→group→region."""
    # Commentaires : `//` jusqu'à fin de ligne (les chemins peuvent contenir des espaces).
    lines = [line.split("//", 1)[0] for line in text.splitlines()]
    body = "\n".join(lines)

    scopes: dict[str, dict[str, str]] = {"global": {}, "master": {}, "group": {}}
    control: dict[str, str] = {}
    regions: list[dict[str, str]] = []
    unknown: set[str] = set()

    current: dict[str, str] | None = None
    current_name = ""
    position = 0
    for match in _HEADER_RE.finditer(body):
        _consume(body[position : match.start()], current, unknown)
        position = match.end()
        name = match.group(1)
        current_name = name
        if name == "control":
            current = control
        elif name in scopes:
            # Une nouvelle section réinitialise son niveau et ceux du dessous.
            scopes[name] = {}
            if name == "global":
                scopes["master"] = {}
            if name in ("global", "master"):
                scopes["group"] = {}
            current = scopes[name]
        elif name == "region":
            merged = {**scopes["global"], **scopes["master"], **scopes["group"]}
            regions.append(merged)
            current = regions[-1]
        else:  # curve/effect : ignorés
            current = None
    _consume(body[position:], current, unknown)
    del current_name

    return SfzParseResult(
        regions=[r for r in regions if "sample" in r],
        default_path=control.get("default_path", ""),
        unknown_opcodes=unknown,
    )


def _consume(chunk: str, target: dict[str, str] | None, unknown: set[str]) -> None:
    """`opcode=valeur` par ligne ; la valeur court jusqu'à l'opcode suivant
    (les chemins `sample=` peuvent contenir des espaces)."""
    for line in chunk.splitlines():
        starts = list(_OPCODE_START_RE.finditer(line))
        for index, match in enumerate(starts):
            value_end = starts[index + 1].start() if index + 1 < len(starts) else len(line)
            opcode = match.group(1)
            value = line[match.end() : value_end].strip()
            if target is None:
                continue
            if opcode not in _KNOWN:
                unknown.add(opcode)
                continue
            target[opcode] = value


def import_sfz(
    sfz_path: Path,
    instrument_id: str,
    name: str,
    family: str,
    license_name: str,
) -> Orphinst:
    """Convertit un fichier SFZ en modèle `.orphinst`.

    Les chemins d'échantillons restent relatifs au dossier du SFZ : le paquet
    d'instrument est ce dossier (le TOML est écrit à côté du .sfz).
    """
    parsed = parse_sfz(sfz_path.read_text(encoding="utf-8", errors="replace"))
    if not parsed.regions:
        raise ValueError(f"aucune région exploitable dans {sfz_path.name}")

    zones_by_layer: dict[tuple[int, int, int], list[Zone]] = {}
    envelopes: list[tuple[float, float, float, float]] = []
    for region in parsed.regions:
        sample = (parsed.default_path + region["sample"]).replace("\\", "/")
        if "key" in region:
            lo = hi = root = _note_to_midi(region["key"])
        else:
            lo = _note_to_midi(region.get("lokey", "0"))
            hi = _note_to_midi(region.get("hikey", "127"))
            root = _note_to_midi(region.get("pitch_keycenter", str(min(max(60, lo), hi))))
        lovel = int(region.get("lovel", "0"))
        hivel = int(region.get("hivel", "127"))
        seq = int(region.get("seq_position", "1"))

        loop_mode = region.get("loop_mode", "no_loop")
        loop_start = int(float(region.get("loop_start", region.get("loopstart", "0"))))
        loop_end = int(float(region.get("loop_end", region.get("loopend", "0"))))
        loop = Loop(
            start=loop_start,
            end=loop_end,
            mode="forward"
            if loop_mode in ("loop_continuous", "loop_sustain") and loop_end > loop_start
            else "off",
        )
        zone = Zone(
            key_range=(min(lo, hi), max(lo, hi)),
            root_key=min(127, max(0, root)),
            sample=sample,
            loop=loop,
            fine_tune_cents=max(-1200, min(1200, int(float(region.get("tune", "0"))))),
            gain_centi_db=max(-6000, min(1200, round(float(region.get("volume", "0")) * 100))),
        )
        zones_by_layer.setdefault((lovel, hivel, seq), []).append(zone)
        envelopes.append(
            (
                float(region.get("ampeg_attack", "0.001")),
                float(region.get("ampeg_decay", "0.1")),
                float(region.get("ampeg_sustain", "100")) / 100.0,
                float(region.get("ampeg_release", "0.1")),
            )
        )

    layers = [
        Layer(velocity_range=(lovel, hivel), round_robin=seq, zones=zones)
        for (lovel, hivel, seq), zones in sorted(zones_by_layer.items())
    ]
    count = len(envelopes)
    envelope = Envelope(
        attack=min(60.0, sum(e[0] for e in envelopes) / count),
        decay=min(60.0, sum(e[1] for e in envelopes) / count),
        sustain=min(1.0, max(0.0, sum(e[2] for e in envelopes) / count)),
        release=min(60.0, sum(e[3] for e in envelopes) / count),
    )
    return Orphinst(
        instrument=InstrumentMeta(id=instrument_id, name=name, family=family, license=license_name),
        layers=layers,
        envelope=envelope,
    )
