#!/usr/bin/env bash
# Porte de sortie M0 (SPEC §13) : un .orph créé en TOML est compilé, relu en C,
# Python et TS, round-trip validé — plus contrôle de fraîcheur des fixtures
# binaires commitées. Exécutable localement et en CI (job m0-roundtrip).
set -euo pipefail

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$ROOT"

echo "== 1/6 — outillage flatc épinglé"
contracts/toolchain/build-flatc.sh

echo "== 2/6 — verrou de compatibilité des schémas"
python3 contracts/check_compat.py check

echo "== 3/6 — génération des contrats Python + TS"
python3 contracts/generate.py

echo "== 4/6 — build C, tests C (round-trip octet à octet inclus)"
cmake -B build >/dev/null
cmake --build build -j"$(nproc)" >/dev/null
ctest --test-dir build --output-on-failure

echo "== 5/6 — fraîcheur des fixtures binaires commitées"
ORPH_COMPILE=build/tools/orph-compile/orph-compile
for name in minimal full; do
    "$ORPH_COMPILE" "contracts/fixtures/$name.orph.toml" -o "/tmp/$name.orph"
    cmp "/tmp/$name.orph" "contracts/fixtures/$name.orph" || {
        echo "ERREUR : contracts/fixtures/$name.orph n'est plus à jour vis-à-vis du TOML." >&2
        echo "Regénérer : $ORPH_COMPILE contracts/fixtures/$name.orph.toml -o contracts/fixtures/$name.orph" >&2
        echo "puis régénérer les goldens (voir bindings/python/tests/test_score.py)." >&2
        exit 1
    }
    "$ORPH_COMPILE" --validate "contracts/fixtures/$name.orph" >/dev/null
done

echo "== 6/6 — lecteurs Python et TS contre les goldens canoniques"
uv sync --all-packages --quiet
uv run pytest bindings/python/tests -q
pnpm --filter @orphee/contracts test

echo
echo "M0 round-trip : OK — critère de sortie M0 validé."
