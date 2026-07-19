"""CLI `orph-inst` (SPEC §7.1, PLAN M4-1.1).

orph-inst validate  PAQUET/                 # TOML + échantillons présents
orph-inst build     PAQUET/ -o inst.orphinst [--profile mcu --out-dir DIR]
orph-inst decompile inst.orphinst [-o inst.toml]
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from orph_inst.compile import compile_orphinst, decompile_orphinst
from orph_inst.model import Orphinst
from orph_inst.profile import apply_profile


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="orph-inst", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    p_validate = sub.add_parser("validate", help="valide un paquet d'instrument")
    p_validate.add_argument("package", type=Path)

    p_build = sub.add_parser("build", help="compile un paquet vers le binaire .orphinst")
    p_build.add_argument("package", type=Path)
    p_build.add_argument("-o", "--output", type=Path, required=True)
    p_build.add_argument("--profile", help="applique un profil déclaré (ex. mcu) avant compilation")
    p_build.add_argument(
        "--out-dir", type=Path, help="dossier du paquet dégradé (requis avec --profile)"
    )

    p_decompile = sub.add_parser("decompile", help="binaire .orphinst → TOML")
    p_decompile.add_argument("input", type=Path)
    p_decompile.add_argument("-o", "--output", type=Path)

    args = parser.parse_args(argv)
    try:
        return _run(args)
    except (ValueError, OSError) as exc:
        print(f"orph-inst : {exc}", file=sys.stderr)
        return 1


def _run(args: argparse.Namespace) -> int:
    if args.command == "validate":
        model = Orphinst.load(args.package)
        missing = model.validate_samples(args.package)
        if missing:
            print(f"échantillons manquants : {', '.join(missing)}", file=sys.stderr)
            return 1
        print(f"{model.instrument.id} : OK ({len(model.layers)} couche(s))")
        return 0

    if args.command == "build":
        model = Orphinst.load(args.package)
        if args.profile:
            if not args.out_dir:
                raise ValueError("--out-dir est requis avec --profile")
            model = apply_profile(model, args.package, args.out_dir, args.profile)
        args.output.write_bytes(compile_orphinst(model))
        print(f"{args.output} ({args.output.stat().st_size} octets)")
        return 0

    if args.command == "decompile":
        model = decompile_orphinst(args.input.read_bytes())
        raw = model.to_toml_bytes()
        if args.output:
            args.output.write_bytes(raw)
        else:
            sys.stdout.write(raw.decode())
        return 0

    raise ValueError(f"commande inconnue : {args.command}")


if __name__ == "__main__":
    raise SystemExit(main())
