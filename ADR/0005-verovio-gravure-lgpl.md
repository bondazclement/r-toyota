# ADR-0005 — Verovio (LGPL-3.0) pour la gravure de partition dans l'UI

- **Statut** : acceptée
- **Date** : 2026-07-19
- **Références SPEC** : §4.7 (rendu Verovio), §12 (licences — copyleft ⇒ ADR)

## Contexte

La SPEC demande un rendu gravé de la partition dans l'UI web (M3). Verovio,
nommé par la SPEC, est le graveur de référence (MEI/MusicXML → SVG), disponible
en WASM sur npm — mais sous **LGPL-3.0-or-later**, quand le reste du projet est
sous Apache-2.0 et que la politique SPEC §12 impose un ADR pour tout copyleft.

## Options considérées

1. **Verovio (npm, WASM) chargé dynamiquement** — gravure de qualité
   professionnelle, nommé par la SPEC ; LGPL, ~7 Mo.
2. OpenSheetMusicDisplay (BSD-3-Clause) — licence plus simple, mais gravure
   moins aboutie et dépendance VexFlow ; s'écarte de la SPEC.
3. abcjs (MIT) — exigerait une conversion MusicXML → ABC avec perte
   (accords, voix multiples).

## Décision

Option 1. La LGPL est un copyleft **faible** dont les obligations sont
remplies telles quelles par notre usage :

- le paquet npm est utilisé **non modifié** (version épinglée 6.2.0) ;
- il est chargé par **import dynamique** dans un chunk séparé (l'équivalent
  d'une liaison dynamique : l'utilisateur peut substituer sa propre version) ;
- aucune source du projet n'en dérive — l'échange se fait par l'API publique
  (`loadData`/`renderToSVG`) ;
- la licence et la provenance sont mentionnées dans `LICENSES.md`.

Le code Apache-2.0 du projet n'est donc pas « contaminé ». Toute
**modification** de Verovio lui-même (fork, patch) devrait être republiée sous
LGPL — interdit sans nouvel ADR.

## Conséquences

- Le moteur (~7 Mo de WASM inliné) n'est téléchargé que sur action «
  Graver la partition » ; le bundle principal reste léger.
- Montée de version : épinglage dans `hosts/web/ui/package.json`, re-tester la
  lecture du MusicXML music21 (couvert par le parcours M3 de l'UI).
