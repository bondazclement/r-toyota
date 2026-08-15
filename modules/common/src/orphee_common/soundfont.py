"""Localisation de la soundfont General MIDI (portable entre distributions).

Le chemin diffère selon le paquet :

- Fedora (`fluid-soundfont-gm`)  : /usr/share/soundfonts/FluidR3_GM.sf2
- Debian/Ubuntu (même paquet)    : /usr/share/sounds/sf2/FluidR3_GM.sf2

`ORPHEE_SOUNDFONT` force un fichier précis (soundfont personnelle, chemin
non standard). La résolution est volontairement paresseuse et sans effet de
bord : elle renvoie `None` si rien n'est installé, aux appelants de décider
(les tests se marquent skip, l'installateur pose le paquet).
"""

from __future__ import annotations

import os
from pathlib import Path

# Emplacements standards, du plus spécifique au plus générique.
CANDIDATE_PATHS: tuple[Path, ...] = (
    Path("/usr/share/soundfonts/FluidR3_GM.sf2"),  # Fedora / openSUSE
    Path("/usr/share/sounds/sf2/FluidR3_GM.sf2"),  # Debian / Ubuntu
    Path("/usr/share/soundfonts/default.sf2"),  # lien de la distribution
    Path("/usr/share/soundfonts/FluidR3_GM2-2.sf2"),
)
CANDIDATE_DIRS: tuple[Path, ...] = (
    Path("/usr/share/soundfonts"),
    Path("/usr/share/sounds/sf2"),
    Path("/usr/local/share/soundfonts"),
)

ENV_VAR = "ORPHEE_SOUNDFONT"


def find_soundfont() -> Path | None:
    """Soundfont GM utilisable, ou `None` si aucune n'est installée."""
    override = os.environ.get(ENV_VAR, "").strip()
    if override:
        path = Path(override)
        return path if path.is_file() else None
    for candidate in CANDIDATE_PATHS:
        if candidate.is_file():
            return candidate
    for directory in CANDIDATE_DIRS:
        if not directory.is_dir():
            continue
        for found in sorted(directory.glob("*.sf2")):
            if found.is_file():
                return found
    return None


def soundfont_or_raise() -> Path:
    """Comme `find_soundfont`, mais lève un message actionnable."""
    path = find_soundfont()
    if path is None:
        raise FileNotFoundError(
            "aucune soundfont General MIDI trouvée. Installez-la "
            "(Fedora : sudo dnf install fluid-soundfont-gm ; "
            "Debian/Ubuntu : sudo apt install fluid-soundfont-gm) "
            f"ou pointez {ENV_VAR} vers un fichier .sf2."
        )
    return path


__all__ = ["CANDIDATE_DIRS", "CANDIDATE_PATHS", "ENV_VAR", "find_soundfont", "soundfont_or_raise"]
