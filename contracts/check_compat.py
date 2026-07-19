#!/usr/bin/env python3
"""Verrou de compatibilité ascendante des schémas FlatBuffers (SPEC §5.1, §9.2).

Un instantané structuré des schémas est commité dans
``contracts/schemas/.lock/schema-lock.json``. Ce script vérifie que toute
évolution par rapport au verrou est **légale** :

- table : les champs existants gardent nom, type et position ; ajouts en fin
  de table uniquement ;
- struct : totalement figée (taille/layout inline, lue par le MCU) ;
- enum : type sous-jacent figé, aucune valeur renommée/renumérotée/supprimée,
  ajouts autorisés ;
- ``root_type`` et ``file_identifier`` figés ; suppression de schéma interdite.

Toute évolution légale doit être enregistrée dans le verrou **dans le même
commit** : ``python3 contracts/check_compat.py update`` (le diff du verrou rend
le changement visible en revue). ``update`` refuse une évolution illégale.

Usage : ``python3 contracts/check_compat.py [check|update]`` — stdlib uniquement.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
SCHEMAS_DIR = ROOT / "contracts" / "schemas"
LOCK_PATH = SCHEMAS_DIR / ".lock" / "schema-lock.json"

_COMMENT_RE = re.compile(r"//[^\n]*")
_ENUM_RE = re.compile(r"enum\s+(\w+)\s*:\s*(\w+)\s*\{([^}]*)\}", re.S)
_STRUCT_RE = re.compile(r"struct\s+(\w+)\s*\{([^}]*)\}", re.S)
_TABLE_RE = re.compile(r"table\s+(\w+)\s*\{([^}]*)\}", re.S)
# Capture aussi une éventuelle valeur par défaut (`x:uint8 = 5;`) : elle fait
# partie du contrat (un changement de défaut change le comportement des
# lecteurs) et sans elle le champ serait invisible du verrou.
_FIELD_RE = re.compile(r"(\w+)\s*:\s*(\[?\w+\]?)\s*(?:=\s*([^;()\s]+))?\s*(?:\([^)]*\))?\s*;")
_ENUM_MEMBER_RE = re.compile(r"(\w+)\s*=\s*(\d+)")
_ROOT_RE = re.compile(r"root_type\s+(\w+)\s*;")
_FILE_ID_RE = re.compile(r'file_identifier\s+"(\w+)"\s*;')

Model = dict[str, Any]


def parse_schema(path: Path) -> Model:
    text = _COMMENT_RE.sub("", path.read_text(encoding="utf-8"))
    enums = {
        name: {"type": etype, "values": dict(_ENUM_MEMBER_RE.findall(body))}
        for name, etype, body in _ENUM_RE.findall(text)
    }
    structs = {name: _FIELD_RE.findall(body) for name, body in _STRUCT_RE.findall(text)}
    tables = {name: _FIELD_RE.findall(body) for name, body in _TABLE_RE.findall(text)}
    root = _ROOT_RE.search(text)
    file_id = _FILE_ID_RE.search(text)
    return {
        "enums": enums,
        "structs": {k: [list(f) for f in v] for k, v in structs.items()},
        "tables": {k: [list(f) for f in v] for k, v in tables.items()},
        "root_type": root.group(1) if root else None,
        "file_identifier": file_id.group(1) if file_id else None,
    }


def snapshot() -> Model:
    return {
        "version": 1,
        "files": {p.name: parse_schema(p) for p in sorted(SCHEMAS_DIR.glob("*.fbs"))},
    }


def _norm_fields(fields: list[list[str]]) -> list[list[str]]:
    """Normalise un verrou d'ancien format (champs sans défaut capturé)."""
    return [field + [""] * (3 - len(field)) for field in fields]


def diff_illegal(locked: Model, current: Model) -> list[str]:
    """Retourne la liste des violations de compatibilité (vide = évolution légale)."""
    errors: list[str] = []
    for fname, lock in locked["files"].items():
        cur = current["files"].get(fname)
        if cur is None:
            errors.append(f"{fname} : schéma supprimé")
            continue
        for attr in ("root_type", "file_identifier"):
            if lock[attr] != cur[attr]:
                errors.append(f"{fname} : {attr} modifié ({lock[attr]} → {cur[attr]})")

        for name, lenum in lock["enums"].items():
            cenum = cur["enums"].get(name)
            if cenum is None:
                errors.append(f"{fname} : enum {name} supprimée")
                continue
            if cenum["type"] != lenum["type"]:
                errors.append(f"{fname} : enum {name} — type {lenum['type']} → {cenum['type']}")
            for member, value in lenum["values"].items():
                if member not in cenum["values"]:
                    errors.append(f"{fname} : enum {name}.{member} supprimée/renommée")
                elif cenum["values"][member] != value:
                    errors.append(
                        f"{fname} : enum {name}.{member} renumérotée ({value} → "
                        f"{cenum['values'][member]})"
                    )

        for name, lfields in lock["structs"].items():
            cfields = cur["structs"].get(name)
            lfields = _norm_fields(lfields)
            if cfields != lfields:
                errors.append(
                    f"{fname} : struct {name} modifiée — les structs sont figées "
                    f"(layout inline lu par le MCU)"
                )

        for name, lfields in lock["tables"].items():
            cfields = cur["tables"].get(name)
            lfields = _norm_fields(lfields)
            if cfields is None:
                errors.append(f"{fname} : table {name} supprimée")
                continue
            if len(cfields) < len(lfields):
                errors.append(f"{fname} : table {name} — champ(s) supprimé(s)")
                continue
            for i, lfield in enumerate(lfields):
                if cfields[i] != lfield:
                    errors.append(
                        f"{fname} : table {name} — champ #{i} {lfield[0]}:{lfield[1]} "
                        f"→ {cfields[i][0]}:{cfields[i][1]} (renommage, renumérotation et "
                        f"changement de défaut interdits)"
                    )
    return errors


def main() -> None:
    mode = sys.argv[1] if len(sys.argv) > 1 else "check"
    current = snapshot()

    if not LOCK_PATH.is_file():
        if mode != "update":
            sys.exit(f"verrou absent ({LOCK_PATH}) — lancer : check_compat.py update")
        locked = None
    else:
        locked = json.loads(LOCK_PATH.read_text(encoding="utf-8"))

    errors = diff_illegal(locked, current) if locked else []
    if errors:
        print("Évolution de schéma ILLÉGALE :", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        sys.exit(1)

    if mode == "update":
        LOCK_PATH.parent.mkdir(parents=True, exist_ok=True)
        LOCK_PATH.write_text(
            json.dumps(current, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        print(f"verrou mis à jour : {LOCK_PATH.relative_to(ROOT)}")
    elif mode == "check":
        if locked != current:
            sys.exit(
                "Évolution légale détectée mais verrou non à jour — lancer "
                "`python3 contracts/check_compat.py update` et commiter le verrou "
                "dans le même commit."
            )
        print("contracts-compat : OK")
    else:
        sys.exit(f"mode inconnu : {mode} (check|update)")


if __name__ == "__main__":
    main()
