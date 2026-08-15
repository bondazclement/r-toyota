"""Bibliothèque d'amorçage (SPEC §7.2) — corpus, licences, provenance.

La source d'amorçage embarquée est **FluidR3_GM** (MIT, paquet Debian
`fluid-soundfont-gm`) : 189 presets → largement ≥ 100 instruments indexables
(critère M4-1.5). Les autres bibliothèques recommandées par la SPEC sont
décrites ici avec URL et licence vérifiée ; `scripts/fetch_corpus.py` les
télécharge quand le réseau le permet (volumineuses : hors CI).

La provenance (`source`) permet au moteur de rendu de choisir sa voie :
- `sf2` : rendu FluidSynth directement depuis la soundfont (pas d'extraction) ;
- `orphinst` : paquet complet sur disque, rendu par le sampler maison.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from orphee_common.soundfont import find_soundfont

from orphee_instruments.importers.sf2 import list_presets
from orphee_instruments.taxonomy import slugify

# Résolue à l'import : le chemin dépend de la distribution (voir
# orphee_common.soundfont). Reste une valeur de repli si rien n'est installé,
# pour que les appels `path.is_file()` restent naturels côté appelants.
DEFAULT_SF2 = find_soundfont() or Path("/usr/share/soundfonts/FluidR3_GM.sf2")


@dataclass(frozen=True)
class SourceRef:
    """Provenance d'un instrument indexé."""

    kind: Literal["sf2", "orphinst"]
    path: str  # .sf2 ou dossier du paquet .orphinst
    bank: int = 0
    program: int = 0


@dataclass(frozen=True)
class LibraryInstrument:
    instrument_id: str
    name: str
    family: str
    license: str
    library: str
    source: SourceRef


# Bibliothèques recommandées (SPEC §7.2) — licence vérifiée avant usage.
RECOMMENDED_LIBRARIES: tuple[dict[str, str], ...] = (
    {
        "name": "FluidR3_GM",
        "license": "MIT",
        "url": "paquet Debian fluid-soundfont-gm",
        "note": "corpus d'amorçage embarqué (189 presets GM)",
    },
    {
        "name": "Salamander Grand Piano v3",
        "license": "CC-BY-3.0",
        "url": "https://freepats.zenvoid.org/Piano/acoustic-grand-piano.html",
        "note": "SFZ 48 kHz, 16 couches de vélocité",
    },
    {
        "name": "VSCO-2 Community Edition",
        "license": "CC0-1.0",
        "url": "https://vis.versilstudios.com/vsco-community.html",
        "note": "orchestre complet, SFZ",
    },
    {
        "name": "Sonatina Symphonic Orchestra",
        "license": "CC-BY-SA-3.0",
        "url": "https://github.com/peastman/sso",
        "note": "copyleft partage à l'identique : échantillons seulement, pas de code",
    },
    {
        "name": "Karoryfer Samples",
        "license": "CC-BY-4.0",
        "url": "https://www.karoryfer.com/karoryfer-samples",
        "note": "basses, guitares, insolites — SFZ",
    },
    {
        "name": "Philharmonia Orchestra Samples",
        "license": "CC-BY-SA-4.0 (usage non commercial recommandé : vérifier CGU)",
        "url": "https://philharmonia.co.uk/resources/sound-samples/",
        "note": "notes isolées MP3 — import dossier",
    },
)


def bootstrap_fluid_gm(sf2_path: Path = DEFAULT_SF2) -> list[LibraryInstrument]:
    """Corpus d'amorçage : un instrument par preset de FluidR3_GM."""
    instruments = []
    for preset in list_presets(sf2_path):
        slug = slugify(preset.name)
        suffix = f"-kit-{preset.program}" if preset.bank == 128 and not slug else ""
        instruments.append(
            LibraryInstrument(
                instrument_id=f"fluidr3-gm.{slug}{suffix}",
                name=preset.name,
                family=preset.family,
                license="MIT",
                library="FluidR3_GM",
                source=SourceRef(
                    kind="sf2",
                    path=str(sf2_path),
                    bank=preset.bank,
                    program=preset.program,
                ),
            )
        )
    # Unicité des ids (certaines soundfonts dupliquent des noms de presets).
    seen: dict[str, int] = {}
    unique: list[LibraryInstrument] = []
    for item in instruments:
        count = seen.get(item.instrument_id, 0)
        seen[item.instrument_id] = count + 1
        if count:
            item = LibraryInstrument(
                instrument_id=f"{item.instrument_id}-{count + 1}",
                name=item.name,
                family=item.family,
                license=item.license,
                library=item.library,
                source=item.source,
            )
        unique.append(item)
    return unique
