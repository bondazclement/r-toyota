# orphee.transcribe — Module 1 (transcription automatique)

**Ce qu'il fait (état M1)** : ingestion d'un fichier audio à compatibilité très
large — sondage `ffprobe`, décodage `ffmpeg` sandboxé (WAV float32 44,1 kHz),
mesure LUFS (jamais appliquée), tags — puis séparation en 6 stems
(`drums, bass, vocals, guitar, piano, other`) avec détection de présence,
encodage FLAC vers le BlobStore. Pipeline reprenable, cache par étape
(`étape/{hash}/{impl}-{version}`). Le rythme, la transcription, les accords et
l'appariement d'instruments arrivent en M2–M4 (voir PLAN.md).

**Entrées / sorties** : fichier audio → `AudioAsset` + `StemSet`
(contrats `audio.fbs`). Voir `module.toml`.

**Séparateurs** (`SourceSeparator`, SPEC §14.4) :

| Impl. | Usage | Notes |
|---|---|---|
| `bandsplit` | tests hermétiques, mode dégradé | filtres Butterworth par bandes — déterministe, ne sépare pas réellement les instruments |
| `demucs` | serveur (extra `[demucs]`) | `htdemucs_6s`, repli `htdemucs` 4 stems ; CUDA si présent ; `overlap=0.25`, `shifts=1` (5 en mode qualité) |

**Cibles** : `server`, `desktop`.

**Tester isolément** (sans torch — le repli déterministe couvre le contrat) :

```sh
uv run pytest modules/transcribe/tests
```

Le vrai Demucs est exercé par le job CI nightly et sur le serveur (image
worker : modèles téléchargés au build, SPEC §10).
