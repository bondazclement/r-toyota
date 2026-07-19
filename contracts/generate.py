#!/usr/bin/env python3
"""Génère le code des contrats FlatBuffers pour Python et TypeScript.

Le code généré n'est jamais commité (SPEC §3.2) ; il est écrit directement dans
les paquets consommateurs (ADR-0002) :

- Python : ``bindings/python/src/orphee_contracts/gen/`` (``--gen-onefile``,
  un module autonome par schéma, sans import croisé) ;
- TypeScript : ``contracts/ts/src/gen/``.

La génération C (flatcc) est faite par CMake, pas ici.

Usage : ``python3 contracts/generate.py`` — stdlib uniquement.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCHEMAS_DIR = ROOT / "contracts" / "schemas"
TOOLCHAIN_DIR = ROOT / "contracts" / "toolchain"
PY_OUT = ROOT / "bindings" / "python" / "src" / "orphee_contracts" / "gen"
TS_OUT = ROOT / "contracts" / "ts" / "src" / "gen"

SCHEMAS = [
    "common.fbs",
    "score.fbs",
    "instrument.fbs",
    "audio.fbs",
    "event.fbs",
    "job.fbs",
    "match.fbs",
]


def find_flatc() -> Path:
    """Localise flatc à la version épinglée (ADR-0002), sinon échoue clairement."""
    pinned = (TOOLCHAIN_DIR / "VERSION").read_text(encoding="utf-8").strip()
    candidates: list[Path] = []
    import os

    if env := os.environ.get("ORPHEE_FLATC"):
        candidates.append(Path(env))
    candidates.append(TOOLCHAIN_DIR / "dist" / "flatc")
    if on_path := shutil.which("flatc"):
        candidates.append(Path(on_path))

    for candidate in candidates:
        if not candidate.is_file():
            continue
        out = subprocess.run(
            [str(candidate), "--version"], capture_output=True, text=True, check=False
        ).stdout
        if pinned in out:
            return candidate
        print(f"ignoré : {candidate} ({out.strip()!r} ≠ {pinned})", file=sys.stderr)

    sys.exit(
        f"flatc v{pinned} introuvable. Lancer d'abord : contracts/toolchain/build-flatc.sh\n"
        f"(ou définir ORPHEE_FLATC vers un binaire à la bonne version)"
    )


def run_flatc(flatc: Path, args: list[str]) -> None:
    schema_paths = [str(SCHEMAS_DIR / s) for s in SCHEMAS]
    cmd = [str(flatc), *args, "-I", str(SCHEMAS_DIR), *schema_paths]
    subprocess.run(cmd, check=True)


def main() -> None:
    do_python = "--ts-only" not in sys.argv
    do_ts = "--python-only" not in sys.argv
    # La liste SCHEMAS fixe l'ordre de génération mais doit couvrir exactement
    # le répertoire : un .fbs ajouté sans mise à jour de la liste échoue ici.
    actual = sorted(p.name for p in SCHEMAS_DIR.glob("*.fbs"))
    if sorted(SCHEMAS) != actual:
        sys.exit(
            f"SCHEMAS désynchronisé du répertoire : liste={sorted(SCHEMAS)} vs "
            f"répertoire={actual} — mettre à jour contracts/generate.py "
            f"(et contracts/CMakeLists.txt, contracts/ts/src/index.ts)"
        )

    flatc = find_flatc()

    targets = [d for d, wanted in ((PY_OUT, do_python), (TS_OUT, do_ts)) if wanted]
    for out_dir in targets:
        if out_dir.exists():
            shutil.rmtree(out_dir)
        out_dir.mkdir(parents=True)

    if do_python:
        run_flatc(flatc, ["--python", "--gen-onefile", "-o", str(PY_OUT)])
        (PY_OUT / "__init__.py").touch()
        expected_py = [PY_OUT / f"{Path(s).stem}_generated.py" for s in SCHEMAS]
        if missing_py := [p.name for p in expected_py if not p.is_file()]:
            sys.exit(f"génération Python incomplète : {missing_py}")
    if do_ts:
        run_flatc(flatc, ["--ts", "-o", str(TS_OUT)])
        if not (TS_OUT / "score.ts").is_file():
            sys.exit("génération TypeScript incomplète")

    done = [str(d.relative_to(ROOT)) for d in targets]
    print(f"OK — {', '.join(done)}")


if __name__ == "__main__":
    main()
