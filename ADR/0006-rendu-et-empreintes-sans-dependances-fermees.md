# ADR-0006 — Rendu et empreintes M4 : moteurs interchangeables, licences propres

- **Statut** : acceptée
- **Date** : 2026-07-19
- **Références SPEC** : §4.8, §7.2, §7.3, §12 ; PLAN M4-1.3, M4-2.1, M4-2.3

## Contexte

Trois briques prévues par le PLAN pour M4 posent un problème de licence ou de
disponibilité :

1. **sf2utils** (import SF2) est **GPLv3+** — copyleft fort, exclu par la
   politique SPEC §12 pour un projet Apache-2.0 (l'import Python constitue une
   œuvre combinée) ;
2. **sfizz** (rendu SFZ de référence) n'existe ni en paquet Ubuntu 24.04 ni en
   wheel PyPI : l'intégrer imposerait un build C++ complet dans la CI ;
3. **PANNs CNN14 / OpenL3** (embeddings appris) exigent ~300 Mo de poids
   externes (Zenodo/GitHub releases), irrécupérables depuis l'environnement de
   build et indésirables en CI hermétique ; OpenL3 dépend en plus de
   TensorFlow (exclu par ADR-0004).

## Décision

1. **Parseur SF2 maison** (`orphee_instruments/importers/sf2parse.py`) :
   lecture de la structure « hydra » publiquement documentée (SoundFont
   Technical Specification 2.04). Sous-ensemble suffisant (presets, zones,
   plages clavier/vélocité, boucles, PCM 16 bits, enveloppe) — vérifié à
   l'identique de sf2utils sur FluidR3_GM (188 presets, mêmes zones).
2. **Rendu** derrière le `Protocol Renderer` : **FluidSynth en sous-processus**
   (binaire système LGPL-2.1, jamais lié — la LGPL n'impose alors rien) pour
   les sources SF2 ; **sampler maison déterministe** pour les paquets
   `.orphinst` (même chemin de lecture des zones que jouera `orphee-core`).
   sfizz reste branchable derrière la même interface le jour où un paquet
   propre existe.
3. **Embeddings** derrière le `Protocol EmbeddingModel` : implémentation par
   défaut `melproj` (statistiques log-mel projetées par matrice aléatoire
   **figée par graine**, 512 d, L2-normalisées) — déterministe, hermétique,
   sans poids. PANNs se branche par configuration (`ORPHEE_EMBEDDING`) sur un
   serveur qui peut télécharger ses poids ; la classification de famille
   AudioSet est alors disponible, sinon la famille vient des métadonnées
   d'import (taxonomie GM) et du vote des voisins.

## Conséquences

- Aucune dépendance GPL/AGPL dans l'arbre ; FluidSynth n'est utilisé qu'en
  sous-processus (documenté dans LICENSES.md).
- La qualité d'appariement de `melproj` est inférieure à un embedding appris :
  acceptable au critère M4 (top-10 plausible et expliqué) parce que l'étage A
  (descripteurs interprétables) porte l'essentiel de la discrimination
  timbrale ; re-évaluer PANNs pour la production (poids CC0/Apache).
- Toute montée de version du parseur SF2 doit re-passer les tests d'import
  FluidR3_GM (round-trip .orphinst inclus).
