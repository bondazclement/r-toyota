# Projet **Orphée** — Spécification technique

> Suite logicielle modulaire pour le travail de projets musicaux.
> Document de cadrage destiné à un agent de développement (Claude Code / Fable 5) sur repo neuf.
> Version 0.1 — document faisant autorité sur les choix techniques.

---

## 0. Comment lire ce document

Ce document est **normatif**. Les mots-clés suivants sont utilisés :

- **DOIT** : contrainte non négociable, un écart bloque la revue.
- **DEVRAIT** : recommandation forte, un écart doit être justifié dans une ADR (§13).
- **PEUT** : optionnel.

L'agent de développement ne doit pas ré-arbitrer les choix de §3 à §7 sans ouvrir une ADR.

---

## 1. Vision et périmètre

### 1.1 Intention

Orphée est une **suite d'outils musicaux modulaires**, pas une application web. La web app n'est
qu'un *hôte* parmi d'autres. Le même noyau doit tourner :

| Cible | Matériel type | Rôle |
|---|---|---|
| `server` | UpCloud, Ubuntu 24.04 LTS, x86_64 | Analyse lourde, API, UI web (cible immédiate) |
| `desktop` | PC Linux/Windows/macOS | Station de travail complète |
| `sbc` | Raspberry Pi 4/5 (ARM64) | Instrument autonome, lecteur temps réel |
| `mcu` | Teensy 4.1 / RP2350 / ESP32-S3 | Clavier de synthé, pads de boîte à rythmes |
| `wasm` | Navigateur | Prévisualisation audio côté client |

### 1.2 Le principe structurant

Trois choses seulement sont **universelles** et doivent traverser toutes les cibles :

1. **Le format de partition/table de composition** (`.orph`) — §5
2. **Le moteur de son** (`orphee-core`, C11 sans allocation dynamique) — §6
3. **Le format de description d'instrument** (`.orphinst`) — §7

Tout le reste (analyse, IA, UI, base de données) est **hôte-spécifique** et n'a *aucune* obligation
de tourner sur MCU. C'est cette séparation qui rend le projet réalisable ; sans elle, la contrainte
« du serveur à l'Arduino » est intenable.

### 1.3 Avertissement matériel — à lire avant de coder

Un Arduino Uno/Mega (AVR 8 bits, 2–8 ko de RAM) **ne peut pas** faire tourner un sampler polyphonique.
La cible MCU réaliste est un **Teensy 4.1** (Cortex-M7 @600 MHz, FPU simple précision, 1 Mo RAM +
PSRAM optionnelle, slot microSD, audio shield I²S). Alternatives acceptables : RP2350, ESP32-S3.
Le profil `mcu-tiny` (AVR) est **hors périmètre** : au mieux, un séquenceur MIDI sans synthèse.

### 1.4 Module 1 — périmètre du premier livrable

Module `transcribe` : **sans interface physique**, cible `server` uniquement.

Entrée : un fichier audio (compatibilité très large).
Sorties :
- séparation en pistes instrumentales,
- une **partition par piste** (notes quantifiées, MusicXML + `.orph`),
- une **grille d'accords** en notation lettrée (`D`, `G`, `C`, `F`, `Em`, `Am7`, `Csus4`…),
- pour chaque piste, un **classement des instruments/sonorités les plus proches** issus de la
  bibliothèque indexée, avec score de similarité et justification par descripteurs.

Le module 1 est le *producteur* du format universel. Il valide le contrat de §5 sans dépendre
du moteur de son.

---

## 2. Architecture d'ensemble

```
┌───────────────────────────────────────────────────────────────┐
│  HÔTES (host)                                                 │
│  web-host (FastAPI+React) │ native-host (C) │ firmware-host   │
└──────────────┬────────────────────┬──────────────┬────────────┘
               │                    │              │
┌──────────────┴────────────────────┴──────────────┴────────────┐
│  KERNEL — découverte, cycle de vie, bus de messages, registry  │
└──────────────┬────────────────────────────────────────────────┘
               │  contrats FlatBuffers générés (C / Python / TS)
┌──────────────┴────────────────────────────────────────────────┐
│  CONTRACTS  —  Score · Instrument · AudioBuffer · Event · Job  │
└──────────────┬────────────────────────────────────────────────┘
               │
   ┌───────────┴───────────┬───────────────────┬────────────────┐
   │ orphee-core (C11)     │ modules Python     │ modules TS     │
   │ synthèse, mixage, seq │ analyse, MIR, IA   │ UI, édition    │
   │ targets: tous         │ targets: srv/desk  │ targets: web   │
   └───────────────────────┴───────────────────┴────────────────┘
```

### 2.1 Contrat de module

Tout module **DOIT** publier un `module.toml` :

```toml
[module]
id            = "orphee.transcribe"
version       = "0.1.0"
runtime       = "python"          # python | native | ts
targets       = ["server", "desktop"]
description   = "Transcription automatique multi-pistes"

[capabilities]
provides = ["analysis.transcribe"]
requires = ["storage.blob", "compute.torch"]

[io]
inputs  = [{ name = "audio",  type = "AudioAsset" }]
outputs = [
  { name = "score",   type = "Score" },
  { name = "stems",   type = "StemSet" },
  { name = "matches", type = "InstrumentMatchSet" },
]

[resources]
gpu_optional = true
peak_ram_mb  = 6000
```

Le kernel refuse de charger un module dont la cible courante n'est pas dans `targets`.

### 2.2 Câblage inter-modules

| Cible | Transport |
|---|---|
| `mcu` | Appels de fonction directs, table de vtables enregistrée à la compilation. **Aucun** bus dynamique. |
| `sbc`/`desktop` | Bus in-process + socket UNIX, trames FlatBuffers. |
| `server` | JSON-RPC 2.0 sur WebSocket pour le contrôle ; FlatBuffers/MessagePack binaire pour l'audio et les scores. |

Un module **DOIT** être écrit contre l'interface du kernel, jamais contre un transport.

---

## 3. Choix technologiques (arbitrés)

### 3.1 Langages

| Couche | Langage | Justification |
|---|---|---|
| Noyau audio, séquenceur, sampler | **C11** (`-std=c11 -ffreestanding`-compatible) | Seul langage réellement universel : la toolchain Teensy/Arduino est GCC C++, le C se lie trivialement ; bindings Python (cffi), Rust (bindgen), WASM (clang) triviaux. |
| Analyse / MIR / IA | **Python 3.12** | Écosystème MIR incontournable (torch, librosa, demucs). |
| API serveur | **Python 3.12 + FastAPI** | Cohérence avec la couche analyse, pas de second runtime. |
| Frontend | **TypeScript 5 + React 19 + Vite** | — |
| Build système | **CMake ≥ 3.25** (C) + **uv** (Python) + **pnpm** (TS) | — |

**Rust a été écarté** pour le noyau : bon en `no_std`, mais fragmente la chaîne MCU (Teensy/Arduino)
et alourdit les bindings Python/Arduino. Réexaminable en ADR si le noyau dépasse ~15 kLOC.

### 3.2 Sérialisation des contrats

**FlatBuffers** (`flatc`), avec **flatcc** pour la cible C.

Raisons : lecture *zéro-copie* (indispensable sur MCU où on lit une partition depuis la flash sans
la désérialiser), schéma unique, générateurs C / Python / TypeScript officiels, format stable.

- Schémas dans `contracts/schemas/*.fbs`, source de vérité unique.
- Génération en étape de build, code généré **non commité** (sauf pour la cible Arduino où un
  artefact figé est publié dans le repo firmware).
- Un format **texte miroir** (TOML) existe pour l'édition humaine et le diff Git ; un
  compilateur `orph-compile` fait TOML ↔ FlatBuffers.

### 3.3 Stack serveur

| Besoin | Choix | Notes |
|---|---|---|
| API HTTP | FastAPI + Uvicorn | OpenAPI auto, WebSocket natif |
| Files de tâches | **Redis + RQ** | Suffisant pour un serveur unique ; Celery est surdimensionné. Interface `JobQueue` abstraite pour migrer. |
| Base de données | **PostgreSQL 16** + SQLAlchemy 2 + Alembic | Pas de SQLite : recherche vectorielle et JSONB nécessaires. |
| Recherche de similarité timbrale | **pgvector** (extension Postgres) | Évite un service de plus. Bascule vers FAISS/hnswlib si > 5 M vecteurs. |
| Stockage binaire | Filesystem adressé par contenu (`blake3`), abstraction `BlobStore` | Interface S3-compatible prête pour MinIO. |
| Reverse proxy / TLS | **Caddy 2** | TLS automatique, config triviale. |
| Conteneurisation | Docker + Docker Compose | Une image `api`, une `worker`, une `web`. |
| Supervision | systemd + `docker compose` unit | — |
| Observabilité | `structlog` (JSON) + Prometheus `/metrics` + Grafana optionnel | — |

### 3.4 Stack frontend

| Besoin | Choix |
|---|---|
| Framework | React 19 + TypeScript + Vite |
| Styles | Tailwind CSS 4 |
| Composants | Radix UI primitives (headless) |
| État serveur | TanStack Query 5 |
| État client | Zustand |
| Forme d'onde / lecteur | **wavesurfer.js 7** (avec plugin regions) |
| Rendu de partition | **Verovio** (WASM) — rend le MusicXML en SVG |
| Lecture MIDI/audio dans le navigateur | **Tone.js** |
| Graphiques (spectrogrammes, confiance) | **uPlot** (léger) |

---

## 4. Module 1 — `transcribe` : spécification détaillée

### 4.1 Pipeline

```
audio brut
   │ ① décodage & normalisation
   ▼
PCM float32 44.1 kHz
   │ ② analyse rythmique (tempo, beats, downbeats, métrique)
   │ ③ analyse tonale (tonalité, grille d'accords)
   ▼
   │ ④ séparation de sources
   ▼
stems : drums · bass · vocals · guitar · piano · other
   │        ├─ ⑤a transcription (routée par type de stem)
   │        └─ ⑥ empreinte timbrale → ⑦ appariement bibliothèque
   ▼
notes brutes (onset, offset, f0, vélocité)
   │ ⑧ quantification sur la grille métrique
   ▼
Score (.orph) + MusicXML + MIDI + InstrumentMatchSet
```

### 4.2 ① Décodage — compatibilité large

**FFmpeg** (binaire système, invoqué via `subprocess`, pas de wrapper fragile).
Couvre mp3, m4a, mp4, aac, wav, flac, ogg, opus, wma, aiff, alac, ape, mkv, webm, mov…

- Sortie normalisée : WAV PCM float32, **44 100 Hz**, stéréo conservée, pas de normalisation de
  gain destructive (on stocke le gain mesuré, LUFS via `pyloudnorm`).
- Extraction de la piste audio si conteneur vidéo (`-vn`).
- Lecture des métadonnées via `mutagen`.
- Garde-fous : durée max configurable (défaut 15 min), rejet si > 2 canaux (downmix + avertissement).
- **DOIT** valider par sondage (`ffprobe`) avant décodage complet, et retourner une erreur
  structurée `UnsupportedMedia` avec le détail du codec.

### 4.3 ② Rythme

- **`beat_this`** (Foscarin et al., 2024) en moteur principal : beats + downbeats, état de l'art,
  licence permissive.
- **`madmom`** (`RNNDownBeatProcessor` + `DBNDownBeatTrackingProcessor`) en moteur alternatif.
  ⚠️ **Vérifier la licence de madmom avant tout usage commercial** — elle comporte des restrictions.
- Repli déterministe : `librosa.beat.beat_track`.
- Produit : `TempoMap` (tempo par mesure, autorise le rubato), `TimeSignatureMap`, positions de beats
  en secondes → conversion en ticks (PPQ 960).

### 4.4 ③ Tonalité et accords

**Tonalité** : profils de Krumhansl–Schmuckler / Temperley appliqués au chromagramme CQT pondéré
par la durée. Sortie : tonalité globale + carte de modulations par section.

**Accords** — implémentation par défaut, volontairement déterministe et explicable :

1. CQT (`librosa.cqt`, 36 bins/octave) → chromagramme **synchronisé sur les beats** (médiane par beat).
2. Suppression percussive préalable (`librosa.decompose.hpss`) ou usage des stems harmoniques.
3. Dictionnaire de gabarits : `maj, min, dim, aug, sus2, sus4, 7, maj7, min7, min7b5, 6, min6, add9`
   × 12 racines, plus l'état `N` (no chord). Gabarits pondérés (fondamentale > quinte > tierce).
4. Décodage **HMM / Viterbi** avec matrice de transition favorisant la stabilité et les
   mouvements diatoniques dans la tonalité détectée.
5. Détection de basse séparée (stem `bass`) → inversions notées `C/E`.

Backend alternatif enfichable : `autochord` (modèle BTC). L'interface `ChordRecognizer` **DOIT**
permettre de basculer par configuration.

Sortie : `ChordTrack` = liste de `{start_tick, end_tick, root, quality, bass, confidence}`,
rendue en notation lettrée standard (`Em`, `G/B`, `Cmaj7`, `D7sus4`).

### 4.5 ④ Séparation de sources

**Demucs v4 — modèle `htdemucs_6s`** (6 stems : `drums, bass, other, vocals, guitar, piano`).
C'est exactement la granularité demandée pour un enregistrement piano/guitare/batterie.

- Repli `htdemucs` (4 stems) si `htdemucs_6s` indisponible.
- Segmentation en fenêtres avec chevauchement (`overlap=0.25`), `shifts=1` par défaut
  (`shifts=5` en mode qualité, ×5 le temps de calcul).
- Interface `SourceSeparator` abstraite → permet de brancher plus tard **BS-RoFormer** ou
  **Open-Unmix** sans toucher au pipeline.
- **Détection de présence** : un stem dont l'énergie RMS est < −45 dBFS relatif au mixage, ou dont
  la corrélation avec le mixage est négligeable, est marqué `absent` et n'est pas transcrit.
  Cela évite les partitions fantômes de guitare sur un morceau piano-voix.

**Coût** : sur CPU 8 vCPU, compter ~3–6× le temps réel. Prévoir un profil `--fast` (4 stems,
`shifts=0`). Le code **DOIT** détecter CUDA et l'utiliser si présent, sans en dépendre.

### 4.6 ⑤ Transcription — routage par type de stem

| Stem | Moteur | Sortie |
|---|---|---|
| `piano` | **hFT-Transformer** ou **Onsets & Frames**, repli `basic-pitch` | Notes polyphoniques + pédale |
| `guitar` | **basic-pitch** (Spotify, Apache-2.0) + estimation de cordes/frettes | Notes + tablature |
| `bass` | **CREPE** ou `librosa.pyin` (monophonique) + suivi d'onsets | Ligne de basse |
| `vocals` | **CREPE** → contour f0 → segmentation en notes | Mélodie |
| `other` | `basic-pitch` | Notes polyphoniques |
| `drums` | Détection d'onsets (`madmom`/spectral flux) + **classifieur de timbre percussif** | Événements kick / snare / hats / toms / cymbales |

Pour la batterie, si aucun modèle ADT satisfaisant n'est disponible sous licence permissive,
implémenter un classifieur maison : onsets → fenêtre 100 ms → MFCC + centroïde + flatness +
temps d'attaque → petit classifieur (scikit-learn `GradientBoosting`) entraîné sur un jeu
d'échantillons libres. Mapping vers les numéros General MIDI percussion.

Interface commune `Transcriber.transcribe(audio, hints) -> NoteEvent[]`, où `hints` contient
tempo/beats/tonalité déjà estimés. **Tous les moteurs sont enfichables.**

### 4.7 ⑧ Quantification et notation

- Notes → ticks via la `TempoMap`, quantification adaptative : grille 1/16 par défaut, 1/12 (triolets)
  testée et retenue si elle réduit l'erreur quadratique de placement.
- Force de quantification paramétrable (0 = brut, 1 = strict). **Conserver systématiquement les
  timings bruts** dans le `.orph` (champ `raw_onset_us`) : la quantification ne doit jamais
  être destructrice.
- Fusion des notes répétées, suppression des notes < 30 ms ou de vélocité négligeable.
- Détection d'armure et orthographe des altérations (dièse vs bémol) selon la tonalité — via
  **`music21`**, qui sert de modèle de partition côté serveur.
- Exports : **MusicXML** (`.musicxml`), **MIDI** (`.mid`), **`.orph`**, et gravure PDF optionnelle
  via **LilyPond** (rendu asynchrone, non bloquant).
- Portée de percussion dédiée pour la batterie ; portée + tablature pour la guitare.

### 4.8 ⑥⑦ Empreinte timbrale et appariement d'instruments

C'est la partie « quel piano / quelle guitare ». Approche **hybride en deux étages**.

**Étage A — descripteurs interprétables** (`librosa` + implémentations maison) :
centroïde, étalement, asymétrie, aplatissement, flatness, roll-off, MFCC 20 (moyenne + écart-type +
delta), temps d'attaque, temps de décroissance, rapport harmonique/bruit, **inharmonicité**
(critique : distingue piano, guitare nylon, guitare acier), déviation d'enveloppe spectrale,
tristimulus, odd/even harmonic ratio.
→ vecteur `d ∈ ℝ^~120`, normalisé (z-score sur le corpus).

> ⚠️ **`essentia` est sous AGPLv3.** Ne l'introduire que si la licence du projet le permet.
> Par défaut, tout est implémenté sur `librosa` / `numpy` / `scipy`.

**Étage B — embedding appris** : **PANNs (CNN14)** ou **OpenL3** → embedding 512–2048 d.
Classification grossière de famille instrumentale via les têtes AudioSet.

**Fusion** : score = `α · cos(embedding) + β · (1 − dist_mahalanobis(descripteurs))`,
avec `α, β` calibrés sur un jeu de validation. Le score **DOIT** être accompagné d'une
**explication** : les 5 descripteurs qui contribuent le plus à l'appariement
(« attaque très courte, forte inharmonicité → cordes pincées acier »).

**Indexation** : chaque instrument de la bibliothèque est *rendu hors-ligne* (§7.3) sur une grille
de hauteurs (C2, F2, C3, F3, C4, F4, C5, C6) × dynamiques (pp, mf, ff) × articulations. On calcule
l'empreinte de chaque rendu, puis un **centroïde par instrument** + les empreintes individuelles.
Stockage dans Postgres/pgvector. Recherche : k-NN cosinus sur le centroïde, re-classement fin
sur les hauteurs effectivement présentes dans la piste analysée.

**Sortie** : pour chaque piste, top-N (défaut 10) avec `{instrument_id, name, library, score,
family, explanation[], preview_url}`.

### 4.9 Contrat d'API du module

```
POST   /api/v1/projects/{id}/tracks           # upload (multipart ou URL)
POST   /api/v1/tracks/{id}/analyze            # lance le job, retourne job_id
GET    /api/v1/jobs/{job_id}                  # statut, progression par étape
WS     /api/v1/jobs/{job_id}/stream           # progression temps réel
GET    /api/v1/tracks/{id}/stems              # liste + URLs signées
GET    /api/v1/tracks/{id}/score              # .orph | musicxml | midi (Accept / ?format=)
GET    /api/v1/tracks/{id}/chords             # grille d'accords
GET    /api/v1/tracks/{id}/matches            # appariements d'instruments
PATCH  /api/v1/tracks/{id}/score              # corrections manuelles de l'utilisateur
```

Chaque étape du pipeline est **reprenable et mise en cache** (clé = hash du contenu + version du
module + paramètres). Relancer l'accordage sans refaire la séparation Demucs **DOIT** être possible.

---

## 5. Format universel de partition — `.orph`

### 5.1 Principes

- **Temps en ticks entiers**, PPQ = 960. Jamais de flottant pour la position temporelle.
- Événements **triés par tick**, tableaux à taille fixe → lecture séquentielle sans allocation.
- Représentation **runtime** : FlatBuffers, memory-mappable, lisible depuis la flash d'un MCU.
- Représentation **édition** : TOML, versionnable dans Git.
- Compatibilité ascendante : tout ajout est un champ FlatBuffers optionnel, jamais un renommage.

### 5.2 Schéma (extrait `contracts/schemas/score.fbs`)

```fbs
namespace orphee;

table Score {
  format_version:uint16;          // 1
  ppq:uint16;                     // 960
  title:string;
  tempo_map:[TempoPoint];
  time_sig_map:[TimeSigPoint];
  key_map:[KeyPoint];
  tracks:[Track];
  chords:[ChordEvent];
  markers:[Marker];
  provenance:Provenance;          // source, versions des modules, confiances
}

table Track {
  id:uint16;
  name:string;
  kind:TrackKind;                 // Pitched | Percussion | Chord | Automation
  instrument_binding:InstrumentRef;
  notes:[Note];
  controls:[ControlPoint];        // CC, pédale, pitch bend, expression
}

struct Note {
  tick:uint32;
  duration:uint32;
  pitch:uint8;                    // MIDI 0-127
  velocity:uint8;
  channel:uint8;
  articulation:uint8;
  raw_onset_us:uint32;            // timing non quantifié, préservé
  confidence:uint8;               // 0-255
}

struct ChordEvent {
  tick:uint32;
  duration:uint32;
  root:uint8;                     // 0=C … 11=B
  quality:ChordQuality;
  bass:uint8;                     // 255 = pas d'inversion
  confidence:uint8;
}
```

`Note` et `ChordEvent` sont des `struct` FlatBuffers (taille fixe, inline) : un MCU peut itérer
sur le vecteur sans indirection ni parsing.

### 5.3 Outil `orph-compile`

CLI en C (donc utilisable partout) : `orph-compile score.toml -o score.orph`,
`orph-compile --decompile score.orph -o score.toml`, `orph-compile --validate`,
`orph-compile --to-midi`, `orph-compile --profile mcu` (élague les champs non supportés,
vérifie l'empreinte mémoire).

---

## 6. Moteur de son universel — `orphee-core`

### 6.1 Règles de portabilité (non négociables)

1. **C11 strict**, aucun `malloc`/`free` dans le chemin audio. L'hôte fournit un **arena allocator**
   à l'initialisation.
2. Aucune dépendance libc en dehors de `<stdint.h>`, `<stddef.h>`, `<string.h>` (memcpy/memset),
   `<math.h>` (remplaçable par des tables).
3. Aucun I/O, aucun `printf`, aucune exception dans le noyau. L'hôte fait toutes les E/S.
4. Traitement par **blocs de taille fixe** (64 ou 128 échantillons, `ORPHEE_BLOCK_SIZE`).
5. Limites définies à la compilation : `ORPHEE_MAX_VOICES`, `ORPHEE_MAX_TRACKS`,
   `ORPHEE_SAMPLE_MEMORY`.
6. Deux chemins numériques : `float32` (défaut, serveur/Pi/Teensy 4) et `q31` point fixe
   (`ORPHEE_FIXED_POINT`, pour MCU sans FPU). Sélection par macro, API identique.
7. Zéro comportement dépendant de l'endianness dans les fichiers lus.
8. Le noyau **DOIT** compiler avec `-Wall -Wextra -Wpedantic -Werror` sur gcc, clang et
   `arm-none-eabi-gcc`.

### 6.2 Composants

```
orphee-core/
  arena.c        allocateur linéaire fourni par l'hôte
  score_reader.c lecture zéro-copie d'un .orph
  sequencer.c    horloge, tempo map, ordonnancement d'événements
  voice.c        allocation de voix, vol de voix (priorité + âge)
  osc.c          wavetable, BLEP saw/square/tri, bruit
  sampler.c      lecture d'échantillons, interpolation (linéaire | Hermite | sinc),
                 boucles, crossfade, streaming disque OU résident RAM/flash
  env.c          ADSR, courbes exponentielles tabulées
  filter.c       SVF (Chamberlin/TPT), ladder, biquad
  fx_delay.c     delay, chorus, flanger
  fx_reverb.c    réverbération type Freeverb (empreinte mémoire configurable)
  mixer.c        bus, panoramique, sends
  midi.c         parseur MIDI 1.0 sans allocation
```

### 6.3 Backends audio (côté hôte, hors noyau)

| Cible | Backend |
|---|---|
| Desktop / Serveur | **miniaudio** (header unique, MIT, ALSA/WASAPI/CoreAudio) |
| Raspberry Pi | miniaudio → ALSA ; **JACK** optionnel pour la basse latence |
| Teensy 4.1 | I²S + DMA, double buffer |
| Navigateur | AudioWorklet, noyau compilé en WASM (clang `--target=wasm32`) |

Backends MIDI : **RtMidi** (desktop), ALSA seq (Pi), USB-MIDI + scan de matrice GPIO (MCU).

### 6.4 Objectifs de performance

| Cible | Latence | Polyphonie |
|---|---|---|
| Desktop | < 10 ms | ≥ 128 voix |
| Raspberry Pi 4 | < 15 ms | ≥ 32 voix |
| Teensy 4.1 | < 6 ms | ≥ 16 voix (échantillons en PSRAM) |

Chemin audio : **wait-free**. Communication hôte→audio par file SPSC lock-free ; jamais de mutex.

---

## 7. Gestionnaire d'instruments

### 7.1 Format `.orphinst`

Enveloppe TOML + FlatBuffers décrivant un instrument :

```toml
[instrument]
id       = "orphee.piano.salamander-v3"
name     = "Salamander Grand Piano"
family   = "keyboard.piano.grand"
license  = "CC-BY-3.0"
engine   = "sampler"          # sampler | wavetable | physical | fm

[[layers]]
velocity_range = [0, 63]
round_robin    = 1
[[layers.zones]]
key_range   = [21, 24]
root_key     = 22
sample       = "samples/A0v1.flac"
loop         = { start = 0, end = 0, mode = "off" }

[envelope]
attack = 0.001; decay = 0.5; sustain = 0.8; release = 0.4

[profiles.mcu]                 # dégradation pour cible contrainte
max_layers      = 2
sample_rate     = 22050
sample_format   = "pcm_s16"
round_robin     = false
```

Le champ `profiles.mcu` est central : **le même instrument** existe en version studio (multi-couches,
48 kHz, 24 bits) et en version embarquée (2 couches, 22 kHz, 16 bits), générée automatiquement par
`orph-inst build --profile mcu`.

### 7.2 Import

Convertisseurs vers `.orphinst` :
- **SFZ** (format texte ouvert, canonique du projet) — parseur maison + `sfizz` comme référence.
- **SF2 / SF3** — via `sf2utils` ou `fluidsynth` en extraction.
- **Dossiers d'échantillons bruts** — détection de la hauteur (`pyin`) et mapping automatique.
- Note : formats propriétaires (Kontakt, EXS) **hors périmètre** pour raisons légales.

Bibliothèques libres recommandées pour l'amorçage du corpus : FluidR3_GM, Salamander Grand Piano,
VSCO-2 Community Edition, Sonatina Symphonic Orchestra, Karoryfer Samples, Philharmonia Orchestra
Samples. **Vérifier chaque licence** et la stocker dans le champ `license`.

### 7.3 Rendu hors-ligne pour l'indexation

Moteur de rendu : **sfizz** (SFZ) et **FluidSynth** (SF2) pour la phase d'amorçage ; à terme,
`orphee-core` lui-même via un binaire `orph-render` (garantit que l'appariement est calculé sur
le son que le moteur produira réellement).

### 7.4 API

```
GET  /api/v1/instruments?family=&q=&license=
GET  /api/v1/instruments/{id}
GET  /api/v1/instruments/{id}/preview.mp3?pitch=60&velocity=100
POST /api/v1/instruments/import
POST /api/v1/instruments/{id}/reindex
POST /api/v1/instruments/search-by-audio    # upload d'un extrait → top-N similaires
```

---

## 8. Structure du dépôt (monorepo)

```
orphee/
├── SPEC.md                     ← ce document
├── README.md
├── ADR/                        décisions d'architecture
├── contracts/
│   ├── schemas/*.fbs
│   └── gen/                    (non commité, généré au build)
├── core/                       orphee-core, C11
│   ├── include/orphee/
│   ├── src/
│   ├── tests/                  harnais C + fichiers de référence
│   └── CMakeLists.txt
├── tools/
│   ├── orph-compile/           C
│   ├── orph-render/            C
│   └── orph-inst/              Python
├── modules/
│   ├── transcribe/             Module 1 (Python)
│   ├── instruments/            gestionnaire d'instruments (Python)
│   └── template-python/        gabarit de module
├── hosts/
│   ├── web/
│   │   ├── api/                FastAPI
│   │   └── ui/                 React
│   ├── native/                 hôte C (desktop, Pi)
│   └── firmware/
│       └── teensy41/           PlatformIO
├── bindings/
│   ├── python/                 cffi sur orphee-core
│   └── wasm/
├── deploy/
│   ├── docker-compose.yml
│   ├── Dockerfile.api
│   ├── Dockerfile.worker
│   ├── Caddyfile
│   └── systemd/
└── .github/workflows/
```

---

## 9. Qualité, tests, CI

### 9.1 Exigences de test

- **C** : harnais maison (pas de framework lourd), tests *golden-file* — le rendu d'une partition
  de référence est comparé à un WAV de référence avec tolérance RMS. Ces tests **DOIVENT** passer
  identiquement en float32 et en q31 (tolérance élargie pour ce dernier).
- **Python** : `pytest`, couverture ≥ 75 % sur `modules/`. Tests d'intégration du pipeline sur un
  corpus court (10–15 s) de fichiers libres de droits, avec métriques :
  - transcription : F-mesure onset/pitch (tolérance ±50 ms, ±50 cents), seuil de non-régression,
  - accords : exactitude pondérée par la durée,
  - tempo : justesse à ±2 %.
  Ces métriques sont **suivies dans le temps** ; toute régression > 3 % bloque la fusion.
- **TS** : Vitest + Playwright pour un parcours E2E (upload → partition affichée).
- **Portabilité** : le noyau **DOIT** compiler en CI sur `x86_64-linux`, `aarch64-linux` (croisé) et
  `arm-none-eabi` (Cortex-M7), avec un rapport de taille binaire et d'empreinte RAM statique.

### 9.2 CI GitHub Actions

Jobs : `lint` (ruff + mypy strict + clang-format + eslint) · `core-build-matrix` ·
`core-tests` · `python-tests` · `ui-tests` · `contracts-compat` (vérifie qu'aucun champ FlatBuffers
n'a été renommé ou renuméroté) · `docker-build`.

### 9.3 Conventions

- Commits **Conventional Commits**, versionnage **SemVer** par paquet.
- Python : ruff (règles `E,F,I,N,UP,B,SIM`), mypy `--strict`, typage complet obligatoire.
- C : `clang-format` (style LLVM modifié, 4 espaces), pas de macro fonctionnelle non triviale.
- Toute fonction publique du noyau documentée en Doxygen avec sa garantie temps réel
  (`@realtime safe` / `@realtime unsafe`).

---

## 10. Déploiement (cible immédiate : UpCloud Ubuntu 24.04)

```
Caddy (443) ──┬── /            → conteneur web (build statique React)
              ├── /api         → conteneur api (FastAPI/Uvicorn)
              └── /api/*/stream→ WebSocket

conteneurs : api · worker (RQ, ×N) · postgres+pgvector · redis · web
volumes    : blobs/ · models/ · instruments/ · pgdata/
```

Dimensionnement minimal recommandé : **8 vCPU / 16 Go RAM / 160 Go SSD**.
Demucs sur CPU est le goulot d'étranglement ; prévoir un plan GPU si le débit devient un enjeu.

Exigences opérationnelles :
- Les modèles ML sont téléchargés au *build* de l'image, jamais au premier lancement.
- Toute la configuration par variables d'environnement (`pydantic-settings`), fichier `.env.example` fourni.
- Migrations Alembic exécutées au démarrage de `api` via un job d'init.
- Sauvegarde : `pg_dump` quotidien + rsync du répertoire `blobs/`.
- Journalisation JSON structurée, endpoint `/health` et `/metrics`.

---

## 11. Sécurité

- Uploads : validation par `ffprobe`, taille max, extension **et** type MIME réel, nom de fichier
  assaini, stockage hors racine web sous nom adressé par contenu.
- **`ffmpeg` et tout parseur exécutés dans un sous-processus** avec limites (`RLIMIT_AS`, `RLIMIT_CPU`,
  timeout). Idéalement dans le conteneur worker sans accès réseau sortant.
- Authentification : session par cookie `HttpOnly` + JWT court terme pour l'API ; un seul
  utilisateur au départ, mais le modèle de données **DOIT** être multi-utilisateur dès l'origine.
- Rate limiting sur les endpoints d'upload et d'analyse.
- Pas de secret en dur ; `.env` hors Git.

## 12. Licences — point de vigilance

Un tableau `LICENSES.md` **DOIT** être maintenu, listant chaque dépendance, modèle et bibliothèque
d'échantillons avec sa licence. Points d'attention connus, **à vérifier avant intégration** :
`essentia` (AGPL), `madmom` (restrictions), certains poids de modèles MIR (CC-BY-NC), FluidSynth
(LGPL), Verovio (LGPL), et l'intégralité des bibliothèques d'échantillons. Toute dépendance
copyleft fort doit faire l'objet d'une ADR.

---

## 13. Feuille de route

| Jalon | Contenu | Critère de sortie |
|---|---|---|
| **M0** — Fondations | Monorepo, CI, schémas FlatBuffers, `orph-compile`, kernel + `module.toml`, squelette FastAPI/React, docker-compose | Un `.orph` créé en TOML est compilé, relu en C et en Python, round-trip validé en CI |
| **M1** — Ingestion & séparation | Décodage FFmpeg large, stockage, file RQ, Demucs 6 stems, UI d'upload et de lecture des stems | Un mp3 uploadé produit 6 stems écoutables dans le navigateur |
| **M2** — Rythme & transcription | Tempo/beats/downbeats, transcription routée par stem, quantification, export MIDI + MusicXML | F-mesure onset ≥ 0,70 sur le corpus de test piano/guitare |
| **M3** — Accords & notation | Tonalité, grille d'accords lettrée, rendu Verovio, éditeur de corrections | Grille d'accords affichée et corrigeable ; exactitude ≥ 0,65 |
| **M4** — Instruments | Import SFZ/SF2, rendu hors-ligne, empreintes, pgvector, appariement expliqué, gestionnaire d'instruments | Top-10 d'instruments proposé par piste avec justification |
| **M5** — Moteur de son | `orphee-core` complet, lecture d'un `.orph`, sampler, backend miniaudio, binding Python, WASM | Une partition transcrite est rejouée avec les instruments appariés |
| **M6** — Sortie du serveur | Hôte natif, build Raspberry Pi, MIDI in, profils d'instruments dégradés | Le Pi joue un `.orph` depuis un clavier MIDI, latence < 15 ms |
| **M7** — Embarqué | Firmware Teensy 4.1, scan de matrice de touches/pads, échantillons sur microSD/PSRAM | 16 voix polyphoniques, latence < 6 ms, depuis un clavier construit à la main |

M0 à M4 constituent le **Module 1** déployable sur le serveur.

---

## 14. Instructions à l'agent de développement

1. Lire ce document en entier avant d'écrire du code. Ne pas ré-arbitrer §3–§7 sans ADR.
2. **Travailler jalon par jalon.** Ne pas commencer M2 tant que les critères de sortie de M1 ne
   sont pas atteints et vérifiés en CI.
3. **Les contrats d'abord.** Aucun code métier avant que les schémas FlatBuffers de M0 ne soient
   figés et que le round-trip C/Python/TS ne passe.
4. Toute interface pouvant avoir plusieurs implémentations (séparateur, transcripteur, reconnaisseur
   d'accords, moteur d'embedding, file de tâches, stockage) **DOIT** être définie comme un
   `Protocol` Python typé ou une struct de pointeurs de fonction en C, avec au moins une
   implémentation de repli triviale et déterministe pour les tests.
5. **Aucune régression de portabilité** : si un commit casse la compilation `arm-none-eabi` du
   noyau, il est rejeté. Cette contrainte est le cœur du projet.
6. Ouvrir une ADR (`ADR/NNNN-titre.md`, format : contexte / options / décision / conséquences)
   pour tout choix structurant non couvert ici.
7. Documenter chaque module dans son `README.md` : ce qu'il fait, ses entrées/sorties, ses cibles,
   comment le tester isolément.
8. Signaler explicitement tout point de ce document qui se révèle irréalisable ou mal calibré à
   l'usage, plutôt que de contourner silencieusement.
