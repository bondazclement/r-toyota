# Contribuer à Orphée

## Règles de base

1. **`SPEC.md` est normatif.** Les choix des §3–§7 ne se ré-arbitrent pas sans ADR.
2. **Jalon par jalon** : on ne commence pas M(n+1) tant que le critère de sortie de M(n)
   n'est pas vérifié en CI (`PLAN.md`).
3. **Aucune régression de portabilité** : un commit qui casse la compilation
   `arm-none-eabi` du noyau est rejeté.
4. Toute nouvelle dépendance (paquet, modèle ML, bibliothèque d'échantillons) ajoute une
   ligne à `LICENSES.md` dans le même commit. Copyleft fort ⇒ ADR préalable.

## Commits

Format **Conventional Commits** : `type(scope): description`.

Types : `feat`, `fix`, `docs`, `chore`, `refactor`, `test`, `ci`, `perf`.
Scopes usuels : `contracts`, `orph-compile`, `core`, `kernel`, `api`, `ui`, `deploy`,
`transcribe`, `instruments`.

Versionnage **SemVer par paquet** (chaque paquet Python/TS et le noyau ont leur version).

## Qualité

| Couche | Outils | Exigence |
|---|---|---|
| C | `clang-format` (config racine), `-Wall -Wextra -Wpedantic -Werror` sur gcc, clang **et** `arm-none-eabi-gcc` | zéro warning ; fonctions publiques du noyau documentées Doxygen avec `@realtime safe|unsafe` |
| Python | `ruff` (règles `E,F,I,N,UP,B,SIM`), `mypy --strict` | typage complet ; couverture ≥ 75 % sur `modules/` |
| TS | `eslint`, `tsc --noEmit` strict | — |
| Contrats | `contracts/check_compat.py` | jamais de renommage/renumérotation de champ ; ajouts en fin de table uniquement |

## ADR

Toute décision structurante non couverte par la SPEC : copier `ADR/0000-template.md` vers
`ADR/NNNN-titre.md` (numéro suivant), remplir contexte / options / décision / conséquences,
la référencer dans la PR. Un point de la SPEC irréalisable est **signalé** dans une ADR,
jamais contourné silencieusement.

## Tests locaux

Voir le « Démarrage rapide » du `README.md`. La CI exécute : `lint`,
`core-build-matrix` (gcc, clang, aarch64, arm-none-eabi), `core-tests`, `python-tests`,
`ui-tests`, `contracts-compat`, `docker-build`, `m0-roundtrip`.
