"""Taxonomie pointée des familles (SPEC §7.1) + mapping General MIDI.

La famille est une chaîne pointée (`string.guitar.steel`) : les filtres de la
bibliothèque matchent par préfixe. Le mapping GM sert à l'amorçage du corpus
(FluidR3_GM) ; les importeurs SFZ/dossier reçoivent la famille explicitement.
"""

from __future__ import annotations

_GM_BLOCKS: tuple[tuple[range, str], ...] = (
    (range(0, 8), "keyboard.piano"),
    (range(8, 16), "keyboard.chromatic"),
    (range(16, 24), "keyboard.organ"),
    (range(24, 32), "string.guitar"),
    (range(32, 40), "string.bass"),
    (range(40, 48), "string.bowed"),
    (range(48, 56), "ensemble"),
    (range(56, 64), "brass"),
    (range(64, 72), "reed"),
    (range(72, 80), "pipe"),
    (range(80, 88), "synth.lead"),
    (range(88, 96), "synth.pad"),
    (range(96, 104), "synth.fx"),
    (range(104, 112), "world.string"),
    (range(112, 120), "percussion.melodic"),
    (range(120, 128), "fx"),
)

# Raffinements là où la distinction timbrale compte (SPEC §4.8 : nylon/acier).
_GM_REFINED: dict[int, str] = {
    0: "keyboard.piano.grand",
    1: "keyboard.piano.grand",
    2: "keyboard.piano.electric-grand",
    3: "keyboard.piano.honky-tonk",
    4: "keyboard.piano.electric",
    5: "keyboard.piano.electric",
    24: "string.guitar.nylon",
    25: "string.guitar.steel",
    26: "string.guitar.electric-jazz",
    27: "string.guitar.electric-clean",
    28: "string.guitar.electric-muted",
    29: "string.guitar.overdrive",
    30: "string.guitar.distortion",
    31: "string.guitar.harmonics",
    32: "string.bass.acoustic",
    33: "string.bass.electric-finger",
    34: "string.bass.electric-pick",
    35: "string.bass.fretless",
    36: "string.bass.slap",
    37: "string.bass.slap",
    38: "string.bass.synth",
    39: "string.bass.synth",
    40: "string.bowed.violin",
    41: "string.bowed.viola",
    42: "string.bowed.cello",
    43: "string.bowed.contrabass",
    46: "string.harp",
    47: "percussion.melodic.timpani",
    56: "brass.trumpet",
    57: "brass.trombone",
    58: "brass.tuba",
    60: "brass.horn",
    64: "reed.saxophone.soprano",
    65: "reed.saxophone.alto",
    66: "reed.saxophone.tenor",
    67: "reed.saxophone.baritone",
    68: "reed.oboe",
    69: "reed.english-horn",
    70: "reed.bassoon",
    71: "reed.clarinet",
    72: "pipe.piccolo",
    73: "pipe.flute",
    74: "pipe.recorder",
}

PERCUSSION_KIT_FAMILY = "percussion.kit"


def gm_family(bank: int, program: int) -> str:
    """Famille pointée d'un preset General MIDI (bank 128 = kits batterie)."""
    if bank == 128:
        return PERCUSSION_KIT_FAMILY
    if program in _GM_REFINED:
        return _GM_REFINED[program]
    for block, family in _GM_BLOCKS:
        if program in block:
            return family
    raise ValueError(f"programme GM hors plage : {program}")


def slugify(name: str) -> str:
    """`Yamaha Grand Piano` → `yamaha-grand-piano` (segments d'id .orphinst)."""
    cleaned = [c.lower() if c.isascii() and c.isalnum() else "-" for c in name.strip()]
    slug = "".join(cleaned)
    while "--" in slug:
        slug = slug.replace("--", "-")
    return slug.strip("-") or "instrument"
