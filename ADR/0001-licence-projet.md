# ADR-0001 — Licence du projet

- **Statut** : proposée (à valider par le propriétaire du projet)
- **Date** : 2026-07-19
- **Références SPEC** : §12, §14.6

## Contexte

La licence du projet conditionne plusieurs choix aval : `madmom` (restrictions non
commerciales), `essentia` (AGPL-3.0, interdit par défaut), Verovio et FluidSynth (LGPL),
les poids de modèles MIR (souvent CC-BY-NC) et les bibliothèques d'échantillons. Elle doit
être posée dès M0 car `LICENSES.md` et les ADR de dépendances s'y réfèrent.

## Options considérées

1. **Apache-2.0 (tout le repo)** — permissive, clause de brevets explicite (utile pour un
   projet DSP/ML), compatible avec toutes les dépendances permissives prévues, n'empêche
   pas un durcissement ultérieur des modules serveur. Les dépendances LGPL restent
   utilisables en liaison dynamique.
2. **MIT (tout le repo)** — encore plus simple, mais sans clause de brevets.
3. **AGPL-3.0 (tout le repo)** — protégerait contre le SaaS propriétaire mais rendrait le
   noyau inutilisable dans des firmwares/produits tiers, à rebours de la vocation
   « du serveur au MCU » du projet.
4. **Double régime** (noyau + formats permissifs, modules serveur copyleft) — optimal en
   théorie, mais complexité de gouvernance prématurée pour un projet mono-développeur.

## Décision

**Apache-2.0 pour l'ensemble du dépôt** (option 1), fichier `LICENSE` à la racine.
Statut *proposé* : à confirmer explicitement par le propriétaire du projet ; le passage à
l'option 4 resterait possible tant qu'il n'y a pas de contributions externes.

## Conséquences

- `essentia` (AGPL) reste exclu ; `madmom` ne peut être qu'un extra optionnel non activé
  par défaut (restrictions d'usage commercial incompatibles avec une distribution
  Apache-2.0) — ADR dédiée avant activation en M2.
- Verovio/FluidSynth (LGPL) : utilisables en liaison dynamique/WASM isolé, ADR dédiée à
  leur introduction (M3/M4).
- Les en-têtes de fichiers ne portent pas de bannière de licence (le `LICENSE` racine
  fait foi) pour ne pas alourdir le noyau.
