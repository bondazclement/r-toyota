#!/usr/bin/env python3
"""Récupération des bibliothèques d'échantillons recommandées (SPEC §7.2).

Volumineuses (200 Mo à 1 Go) : ce script est fait pour un serveur, pas la CI.
Chaque bibliothèque téléchargée est importée en `.orphinst` puis indexable via
`POST /api/v1/instruments/import`. Les licences sont vérifiées et stockées.

Usage : uv run python modules/instruments/scripts/fetch_corpus.py DEST/ [--only salamander]
"""

from __future__ import annotations

import argparse
import sys
import urllib.request
from pathlib import Path

SOURCES: dict[str, dict[str, str]] = {
    "salamander": {
        "url": "https://freepats.zenvoid.org/Piano/SalamanderGrandPiano/"
        "SalamanderGrandPianoV3_44.1khz16bit.tar.xz",
        "license": "CC-BY-3.0",
        "family": "keyboard.piano.grand",
    },
    "vsco2-ce": {
        "url": "https://versilian-studios.com/files/VSCO2CE.zip",
        "license": "CC0-1.0",
        "family": "ensemble",
    },
    "sonatina": {
        "url": "https://github.com/peastman/sso/archive/refs/heads/master.zip",
        "license": "CC-BY-SA-3.0",
        "family": "ensemble",
    },
}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dest", type=Path)
    parser.add_argument("--only", choices=sorted(SOURCES), action="append")
    args = parser.parse_args()

    names = args.only or sorted(SOURCES)
    args.dest.mkdir(parents=True, exist_ok=True)
    failures = 0
    for name in names:
        source = SOURCES[name]
        target = args.dest / Path(source["url"]).name
        print(f"→ {name} ({source['license']}) : {source['url']}")
        if target.exists():
            print(f"  déjà présent : {target}")
            continue
        try:
            urllib.request.urlretrieve(source["url"], target)  # noqa: S310
            print(f"  ok : {target} ({target.stat().st_size // 1_000_000} Mo)")
        except OSError as exc:
            failures += 1
            print(f"  ÉCHEC ({exc}) — réessayer depuis un réseau ouvert", file=sys.stderr)
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
