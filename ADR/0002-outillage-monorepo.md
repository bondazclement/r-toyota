# ADR-0002 — Outillage du monorepo : versions épinglées et emplacements

- **Statut** : acceptée
- **Date** : 2026-07-19
- **Références SPEC** : §3.1, §3.2, §8

## Contexte

La SPEC impose FlatBuffers (flatc + flatcc), CMake ≥ 3.25, uv et pnpm, mais ne fixe ni
les versions exactes ni certains emplacements (le kernel n'apparaît pas dans l'arbre §8).
La reproductibilité build local / CI / Docker exige des versions épinglées, et les
paquets Ubuntu 24.04 sont trop vieux (`flatc` 2.0.8 alors que les runtimes actuels sont
en 24.x).

## Options considérées

1. `flatc` depuis apt (2.0.8) + runtimes anciens épinglés — versions figées mais
   antédiluviennes, `--gen-onefile` Python indisponible.
2. **`flatc` v24.3.25 construit depuis les sources** (script + cache CI) + runtimes PyPI
   et npm épinglés à 24.3.25 — même version partout, générateurs modernes.
3. Binaires de release GitHub — non reproductibles derrière certains proxys, pas de
   binaire ARM officiel.

## Décision

- **flatc v24.3.25** construit depuis les sources par `contracts/toolchain/build-flatc.sh`
  (mis en cache en CI par clé de version) ; runtimes `flatbuffers==24.3.25` (PyPI) et
  `flatbuffers@24.3.25` (npm). Option 2.
- **flatcc v0.6.1** via CMake `FetchContent` (commit épinglé), runtime C lié statiquement.
- **tomlc99 vendorisé** dans `tools/orph-compile/vendor/` (MIT, deux fichiers) : pas de
  réseau nécessaire pour builder l'outil C.
- **Kernel Python dans `kernel/python/`** (paquet `orphee-kernel`) : la SPEC §8 ne place
  pas le kernel dans l'arbre ; un répertoire racine `kernel/` reflète la couche
  architecturale de la SPEC §2 et laisse la place à un futur `kernel/native/` (C).
- Le code généré des contrats est écrit **dans les paquets consommateurs**
  (`bindings/python/src/orphee_contracts/gen/`, `contracts/ts/src/gen/`), jamais commité,
  produit par `contracts/generate.py` (flatc `--gen-onefile` côté Python).
- Versions d'environnement : Python **3.12**, Node **22**, pnpm **10**, CMake ≥ 3.25.

## Conséquences

- Un seul point de vérité pour la version FlatBuffers (`contracts/toolchain/VERSION`) ;
  toute montée de version passe par une PR dédiée touchant script + runtimes.
- Le build C fonctionne hors-ligne (tomlc99 vendorisé) sauf premier FetchContent de
  flatcc ; la CI met le dépôt flatcc en cache.
- À M7, l'artefact flatcc généré pour le firmware sera figé et commité dans
  `hosts/firmware/` — seule exception à la règle « généré non commité » (SPEC §3.2).
