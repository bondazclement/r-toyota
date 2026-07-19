# ADR-0003 — Lecture des métadonnées : tinytag au lieu de mutagen

- **Statut** : acceptée
- **Date** : 2026-07-19
- **Références SPEC** : §4.2 (« Lecture des métadonnées via mutagen »), §12, §0

## Contexte

La SPEC §4.2 désigne `mutagen` pour lire les tags des fichiers audio. Or
mutagen est sous **GPL-2.0-or-later** : SPEC §12 impose une ADR pour toute
dépendance copyleft fort, et le projet est distribué sous Apache-2.0
(ADR-0001). L'usage est minime (titre + artiste, en lecture seule).

## Options considérées

1. **mutagen (GPL-2.0+)** — le choix nominal de la SPEC ; impose ses termes à
   la distribution du module Python qui l'importe.
2. **tinytag (MIT)** — lecture seule des tags (mp3/m4a/flac/ogg/wav…), API
   triviale, suffisant pour titre/artiste/album/durée.
3. **ffprobe** (déjà présent) — expose aussi les tags dans `format.tags` ;
   couverture des cas de bord (ID3 exotiques) moins bonne.

## Décision

**tinytag** (option 2). Écart assumé vis-à-vis de SPEC §4.2, documenté ici
comme le prévoit SPEC §0/§14.8 : le besoin réel (deux champs en lecture) ne
justifie pas d'embarquer du GPL dans un dépôt Apache-2.0.

## Conséquences

- `LICENSES.md` reste 100 % permissif côté Python.
- Si M2+ exige l'écriture de tags ou des cas de bord ID3 avancés, réévaluer
  (mutagen redevient candidat, avec isolement de licence à arbitrer).
