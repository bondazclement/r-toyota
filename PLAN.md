# Orphée — Plan de développement détaillé

> Plan d'exécution exhaustif dérivé de `SPEC.md` (v0.1, normative).
> Chaque tâche a un identifiant stable (`M<jalon>-<lot>.<n>`), des livrables au niveau fichier,
> des critères d'acceptation vérifiables et ses dépendances.
> Ce plan ne ré-arbitre aucun choix de SPEC §3–§7 ; les points nécessitant une ADR sont marqués **[ADR]**.

---

## 1. Analyse du master prompt — synthèse d'exécution

### 1.1 Invariants qui contraignent tout le plan

1. **Trois artefacts universels** (format `.orph`, moteur `orphee-core` C11, format `.orphinst`)
   traversent toutes les cibles. Tout le reste est hôte-spécifique. Conséquence : les **contrats
   FlatBuffers se figent en premier** (SPEC §14.3) et rien de métier n'est écrit avant que le
   round-trip C/Python/TS passe en CI.
2. **La portabilité `arm-none-eabi` du noyau est bloquante dès M0** — même si le firmware réel
   n'arrive qu'en M7, la CI compile le noyau en croisé dès le premier commit du noyau, sinon la
   dette devient irrattrapable (SPEC §14.5).
3. **Jalon par jalon** : M(n+1) ne démarre pas tant que le critère de sortie de M(n) n'est pas
   vérifié en CI (SPEC §14.2). Le plan ci-dessous est donc strictement séquentiel entre jalons,
   parallèle à l'intérieur d'un jalon.
4. **Toute interface multi-implémentations** (séparateur, transcripteur, accords, embeddings,
   file de tâches, stockage) est un `Protocol` Python / struct de pointeurs de fonction C, avec
   une **implémentation de repli déterministe** livrée en même temps que l'interface — c'est elle
   qui rend les tests rapides et hermétiques (pas de modèle ML en CI unitaire).
5. **Quantification jamais destructrice** (`raw_onset_us` conservé), **temps en ticks entiers**
   (PPQ 960), **compatibilité ascendante FlatBuffers** (jamais de renommage/renumérotation —
   vérifié par le job CI `contracts-compat`).
6. **Licences** : `LICENSES.md` tenu à jour à chaque ajout de dépendance ; copyleft fort ⇒ ADR.

### 1.2 Risques identifiés à l'analyse (traités au §12 du plan)

- Demucs CPU 3–6× temps réel ⇒ le pipeline doit être **reprenable/caché par étape** dès M1,
  pas en fin de projet.
- `htdemucs_6s` a une qualité guitare/piano inférieure aux 4 stems ⇒ la détection de présence
  (−45 dBFS) et l'interface `SourceSeparator` sont livrées dès M1.
- Verovio (LGPL), FluidSynth (LGPL), madmom (restrictions) ⇒ ADR licences dès leur introduction.
- Modèles ML téléchargés au *build* d'image ⇒ image worker volumineuse (~4–6 Go) ; à surveiller
  sur le disque UpCloud 160 Go.
- React 19 / Tailwind 4 sont récents : verrouiller les versions exactes en M0 pour éviter la
  dérive.

### 1.3 Ce que le plan ne couvre volontairement pas

- Profil `mcu-tiny` (AVR) : hors périmètre (SPEC §1.3).
- Formats propriétaires Kontakt/EXS : hors périmètre (SPEC §7.2).
- Multi-serveur / scaling horizontal : hors périmètre v1 (interfaces prêtes : `JobQueue`,
  `BlobStore` S3-compatible).

---

## 2. Stratégie d'exécution

### 2.1 Principes

- **1 tâche = 1 PR** (ou un petit groupe cohérent), Conventional Commits, CI verte obligatoire.
- Chaque lot de travail (WP) liste ses tâches dans l'ordre d'exécution ; les WP d'un même jalon
  marqués ∥ sont parallélisables.
- Definition of Done d'une tâche : code + tests + doc (README du module / Doxygen) + entrée
  `LICENSES.md` si nouvelle dépendance + CI verte.
- Les seuils métriques (F-mesure, exactitude accords…) sont suivis dans
  `modules/transcribe/benchmarks/metrics.json`, comparés en CI, régression > 3 % bloquante.

### 2.2 Vue d'ensemble de l'ordonnancement

```
M0 Fondations        ── repo, contrats, orph-compile, kernel, squelettes, CI, compose
M1 Ingestion         ── décodage, stockage, jobs, Demucs, UI stems
M2 Transcription     ── rythme, transcription par stem, quantification, exports
M3 Accords/Notation  ── tonalité, accords, Verovio, éditeur
M4 Instruments       ── import SFZ/SF2, rendu offline, empreintes, appariement
──────────────────────  Module 1 déployable (serveur UpCloud)
M5 Moteur de son     ── orphee-core complet, miniaudio, binding Python, WASM
M6 Hors serveur      ── hôte natif, Raspberry Pi, MIDI in
M7 Embarqué          ── Teensy 4.1, clavier/pads, microSD/PSRAM
```

---

## 3. Jalon M0 — Fondations

**Objectif** : monorepo outillé, contrats figés, round-trip `.orph` TOML↔binaire↔C↔Python↔TS
validé en CI, squelettes hôte web, docker-compose qui démarre.
**Critère de sortie (SPEC §13)** : un `.orph` créé en TOML est compilé, relu en C et en Python,
round-trip validé en CI.

### WP0.1 — Amorçage du monorepo

| ID | Tâche | Livrables | Acceptation |
|---|---|---|---|
| M0-1.1 | Arborescence monorepo conforme SPEC §8 | dossiers `contracts/ core/ tools/ modules/ hosts/ bindings/ deploy/ ADR/ .github/workflows/` + `README.md` racine réécrit (vision, liens, quickstart) | arbo identique à SPEC §8 |
| M0-1.2 | Conventions & outillage racine | `.editorconfig`, `.gitignore` (gen/, .env, node_modules, build/, .venv), `.clang-format` (LLVM modifié, 4 espaces), `LICENSE` du projet **[ADR-0001 : licence du projet — conditionne essentia/madmom/Verovio]**, `LICENSES.md` initial, `CONTRIBUTING.md` (Conventional Commits, SemVer par paquet, process ADR) | lint racine passe |
| M0-1.3 | Gabarit ADR + premières ADR | `ADR/0000-template.md` (contexte/options/décision/conséquences), `ADR/0001-licence-projet.md` | template utilisable |
| M0-1.4 | Outillage Python racine | `pyproject.toml` workspace uv (Python 3.12 épinglé), config ruff (`E,F,I,N,UP,B,SIM`), mypy `--strict` | `uv sync` + `ruff check` + `mypy` passent |
| M0-1.5 | Outillage TS racine | `pnpm-workspace.yaml`, TS 5 strict, eslint + prettier partagés | `pnpm install` passe |

### WP0.2 — Contrats FlatBuffers (bloquant pour tout le reste)

| ID | Tâche | Livrables | Acceptation |
|---|---|---|---|
| M0-2.1 | Schéma `score.fbs` complet | `contracts/schemas/score.fbs` : `Score`, `Track`, `Note` (struct), `ChordEvent` (struct), `TempoPoint`, `TimeSigPoint`, `KeyPoint`, `Marker`, `ControlPoint`, `Provenance`, `InstrumentRef`, enums `TrackKind`, `ChordQuality` (les 13 qualités SPEC §4.4 + `N`), `Articulation` | `flatc --strict-json` compile ; `Note`/`ChordEvent` sont des structs inline |
| M0-2.2 | Schémas compagnons | `instrument.fbs` (miroir binaire de `.orphinst` : layers, zones, loop, enveloppe, profils), `audio.fbs` (`AudioBuffer`, `AudioAsset`, `StemSet`), `event.fbs` (bus kernel), `job.fbs` (`Job`, `JobStep`, progression), `match.fbs` (`InstrumentMatchSet`, `Explanation`) | `flatc` compile l'ensemble |
| M0-2.3 | Génération multi-langages au build | `contracts/CMakeLists.txt` (flatcc → C), script `contracts/generate.py` (flatc → Python + TS dans `contracts/gen/`, non commité), intégration uv/pnpm | code C/Py/TS généré consommable par les 3 stacks |
| M0-2.4 | Verrou de compatibilité | snapshot `contracts/schemas/.lock/*.json` (empreinte champ/id/type par table) + script `contracts/check_compat.py` | renommage ou renumérotation d'un champ ⇒ échec du script |
| M0-2.5 | Fichiers de référence | `contracts/fixtures/` : `minimal.orph.toml` (1 piste, 4 notes), `full.orph.toml` (multi-pistes, accords, tempo map avec rubato, percussion, contrôleurs), versions binaires générées | fixtures utilisées par tous les tests round-trip |

### WP0.3 — `orph-compile` (CLI C)

| ID | Tâche | Livrables | Acceptation |
|---|---|---|---|
| M0-3.1 | Parseur TOML C vendorisé | `tools/orph-compile/vendor/tomlc99/` (ou équiv. MIT) + entrée `LICENSES.md` | parse les fixtures |
| M0-3.2 | Compilation TOML → `.orph` | `tools/orph-compile/src/{main,compile,toml_read}.c`, validation (ticks croissants, pitch 0–127, ppq=960, tri par tick), erreurs à ligne/colonne | `orph-compile minimal.orph.toml -o out.orph` produit un binaire relu par flatcc |
| M0-3.3 | Décompilation + validation | `--decompile`, `--validate` (mêmes règles sur binaire) | round-trip TOML→orph→TOML sémantiquement identique (comparaison normalisée) |
| M0-3.4 | Export MIDI minimal | `--to-midi` : SMF type 1, tempo map, notes, PPQ 960 | fichier lisible par `mido` dans le test Python |
| M0-3.5 | Profil MCU | `--profile mcu` : élagage champs non supportés, rapport d'empreinte mémoire statique | rapport JSON emis, champs élagués documentés |
| M0-3.6 | Tests | `tools/orph-compile/tests/` harnais C maison (`test_main.c` + macros assert) sur les fixtures | tous verts, `-Wall -Wextra -Wpedantic -Werror` |

### WP0.4 — Kernel (Python d'abord, contrat pour tous les hôtes)

| ID | Tâche | Livrables | Acceptation |
|---|---|---|---|
| M0-4.1 | Modèle `module.toml` | `kernel/manifest.py` : parsing + validation pydantic du manifeste SPEC §2.1 (id, runtime, targets, capabilities, io, resources) | manifestes invalides rejetés avec messages précis |
| M0-4.2 | Registry & cycle de vie | `kernel/registry.py` : découverte des modules (`modules/*/module.toml`), résolution `provides`/`requires`, **refus si cible courante ∉ `targets`** | tests : graphe résolu, cycle détecté, cible refusée |
| M0-4.3 | Bus de messages in-process | `kernel/bus.py` : pub/sub typé sur les événements `event.fbs` ; interface transport abstraite (in-process aujourd'hui, socket UNIX/WebSocket plus tard) — les modules ne voient que l'interface | test : deux modules factices échangent un événement |
| M0-4.4 | Gabarit de module | `modules/template-python/` : `module.toml`, `README.md`, entrypoint, test | le kernel le charge sur cible `server` |

### WP0.5 — Squelette hôte web (API) ∥ WP0.6

| ID | Tâche | Livrables | Acceptation |
|---|---|---|---|
| M0-5.1 | Application FastAPI | `hosts/web/api/app/{main,config,logging}.py` : factory, `pydantic-settings` (tout par env), `structlog` JSON, `/health`, `/metrics` (prometheus-client), versionnement `/api/v1` | `uvicorn` démarre, endpoints répondent |
| M0-5.2 | Base de données | `hosts/web/api/app/db.py` (SQLAlchemy 2 async), Alembic initialisé, migration 0001 : `users`, `projects`, `tracks` (modèle **multi-utilisateur dès l'origine**, SPEC §11) | `alembic upgrade head` sur Postgres 16 |
| M0-5.3 | Auth minimale | session cookie `HttpOnly` + JWT court terme, un utilisateur seedé par variable d'env | login/logout testés |
| M0-5.4 | Lecture `.orph` côté Python | `bindings/python/orphee_contracts/` : wrapper du code flatc généré + helpers typés (`load_score`, `iter_notes`) | round-trip Python sur les fixtures |

### WP0.6 — Squelette hôte web (UI) ∥ WP0.5

| ID | Tâche | Livrables | Acceptation |
|---|---|---|---|
| M0-6.1 | App React | `hosts/web/ui/` : Vite + React 19 + TS strict + Tailwind 4 + Radix, routing (`/login`, `/projects`, `/tracks/:id`), TanStack Query 5, Zustand, client API généré depuis OpenAPI | build sans erreur, page login fonctionnelle |
| M0-6.2 | Lecture `.orph` côté TS | paquet `contracts` TS consommant le code flatc généré | round-trip TS sur les fixtures (Vitest) |

### WP0.7 — Déploiement de base

| ID | Tâche | Livrables | Acceptation |
|---|---|---|---|
| M0-7.1 | Images Docker | `deploy/Dockerfile.api`, `deploy/Dockerfile.worker` (base commune, worker = + torch/ffmpeg, **modèles ML téléchargés au build**), `deploy/Dockerfile.web` (build statique → image Caddy/nginx-like servie par le conteneur web) | images buildent |
| M0-7.2 | Compose + Caddy | `deploy/docker-compose.yml` (api, worker, web, postgres+pgvector, redis, caddy ; volumes `blobs/ models/ instruments/ pgdata/`), `deploy/Caddyfile` (routes SPEC §10), job d'init Alembic avant `api` | `docker compose up` → `/health` OK via Caddy |
| M0-7.3 | systemd + env | `deploy/systemd/orphee.service` (unit compose), `.env.example` complet | doc de déploiement UpCloud dans `deploy/README.md` |

### WP0.8 — CI GitHub Actions (en continu pendant M0)

| ID | Tâche | Livrables | Acceptation |
|---|---|---|---|
| M0-8.1 | Job `lint` | ruff + mypy strict + clang-format --dry-run + eslint | échec si un linter échoue |
| M0-8.2 | Job `core-build-matrix` | gcc x86_64, clang x86_64, croisé `aarch64-linux-gnu`, croisé `arm-none-eabi` (Cortex-M7, `-mcpu=cortex-m7 -mfpu=fpv5-d16`) sur `core/` + `tools/orph-compile` ; **rapport de taille binaire + RAM statique** (`size`, publié en artefact) | les 4 compilations passent en `-Werror` |
| M0-8.3 | Jobs `core-tests`, `python-tests`, `ui-tests` | harnais C, pytest (couverture ≥ 75 % sur `modules/` dès qu'il y a du code), Vitest | verts |
| M0-8.4 | Job `contracts-compat` | exécute `contracts/check_compat.py` contre le lock | rouge si champ renommé/renuméroté |
| M0-8.5 | Job `docker-build` | build des 3 images (sans push) | vert |
| M0-8.6 | **Test de sortie M0** | test d'intégration CI : `minimal.orph.toml` → `orph-compile` → binaire → relecture C (harnais) + Python (pytest) + TS (Vitest), comparaison champ à champ | **critère de sortie M0 vérifié automatiquement** |

**Ordre interne M0** : WP0.1 → WP0.2 → (WP0.3 ∥ WP0.4) → (WP0.5 ∥ WP0.6) → WP0.7 ; WP0.8 au fil de l'eau, M0-8.6 en dernier.

---

## 4. Jalon M1 — Ingestion & séparation

**Objectif** : un fichier audio uploadé est décodé, stocké, séparé en 6 stems écoutables dans le
navigateur, avec progression temps réel.
**Critère de sortie** : un mp3 uploadé produit 6 stems écoutables dans le navigateur.

### WP1.1 — Stockage & modèle de données

| ID | Tâche | Livrables | Acceptation |
|---|---|---|---|
| M1-1.1 | `BlobStore` | `modules/common/blobstore.py` : `Protocol` (put/get/exists/url), impl. filesystem adressé par contenu **blake3**, arborescence `blobs/ab/cd/abcd…`, stockage hors racine web ; interface pensée S3-compatible | tests : idempotence, collision impossible, flux volumineux |
| M1-1.2 | Migrations | Alembic 0002 : `audio_assets` (hash, codec, durée, sample_rate, canaux, LUFS, métadonnées JSONB), `stems`, `jobs`, `job_steps` | upgrade/downgrade OK |
| M1-1.3 | URLs signées | signature HMAC + expiration pour servir stems/preview sans exposer le filesystem | test d'expiration et de falsification |

### WP1.2 — Décodage FFmpeg (SPEC §4.2)

| ID | Tâche | Livrables | Acceptation |
|---|---|---|---|
| M1-2.1 | Sondage `ffprobe` | `modules/transcribe/decode/probe.py` : validation avant décodage, erreur structurée `UnsupportedMedia{codec, détail}` | fichiers piégés (txt renommé .mp3, codec exotique) rejetés proprement |
| M1-2.2 | Décodage sandboxé | `decode/ffmpeg.py` : subprocess avec `RLIMIT_AS`, `RLIMIT_CPU`, timeout ; sortie WAV PCM float32 44 100 Hz stéréo ; `-vn` si conteneur vidéo ; downmix + avertissement si > 2 canaux ; durée max configurable (défaut 15 min) | matrice de formats testée : mp3, m4a/aac, mp4, wav, flac, ogg, opus, aiff, webm, mov (fixtures courtes générées par ffmpeg en CI) |
| M1-2.3 | Mesures & métadonnées | LUFS via `pyloudnorm` (gain stocké, **jamais appliqué**), tags via `mutagen` | valeurs persistées dans `audio_assets` |

### WP1.3 — File de jobs & cache de pipeline

| ID | Tâche | Livrables | Acceptation |
|---|---|---|---|
| M1-3.1 | `JobQueue` | `modules/common/jobqueue.py` : `Protocol` (enqueue/status/progress/cancel), impl. **RQ/Redis** + impl. **synchrone en mémoire** (repli déterministe pour tests) | tests sur les deux impl. |
| M1-3.2 | Orchestrateur de pipeline | `modules/transcribe/pipeline.py` : étapes déclaratives (decode→rhythm→tonal→separate→transcribe→fingerprint→match→quantize), **cache par étape, clé = blake3(contenu) + version module + paramètres**, reprise sur échec, invalidation sélective | relancer une étape aval ne refait pas Demucs (test) |
| M1-3.3 | Progression temps réel | événements de progression par étape → Redis pub/sub → WS `/api/v1/jobs/{id}/stream` ; `GET /api/v1/jobs/{id}` | client WS de test reçoit les transitions |

### WP1.4 — Séparation de sources (SPEC §4.5)

| ID | Tâche | Livrables | Acceptation |
|---|---|---|---|
| M1-4.1 | Interface `SourceSeparator` | `Protocol.separate(pcm, profile) -> StemSet` + **repli déterministe** (filtres passe-bande naïfs, pour tests hermétiques) | pipeline testable sans torch |
| M1-4.2 | Impl. Demucs | `htdemucs_6s`, repli `htdemucs` 4 stems ; `overlap=0.25`, `shifts=1` (5 en mode qualité) ; profil `--fast` (4 stems, shifts=0) ; **détection CUDA sans en dépendre** ; segmentation mémoire-bornée | 6 stems produits sur le corpus de test (job CI nightly, pas en PR) |
| M1-4.3 | Détection de présence | RMS < −45 dBFS relatif au mix ou corrélation négligeable ⇒ stem `absent`, non transcrit | morceau piano-voix ⇒ guitare marquée absente (test corpus) |
| M1-4.4 | Persistance stems | encodage FLAC des stems → BlobStore, lignes `stems` en base | stems re-téléchargeables |

### WP1.5 — API & UI

| ID | Tâche | Livrables | Acceptation |
|---|---|---|---|
| M1-5.1 | Endpoints upload/analyse | `POST /projects/{id}/tracks` (multipart **et** URL ; validation taille max, extension + MIME réel, nom assaini), `POST /tracks/{id}/analyze`, `GET /tracks/{id}/stems` ; **rate limiting** sur upload/analyze | tests API complets, cas d'abus couverts |
| M1-5.2 | UI upload | page projet : drag-and-drop, progression d'upload, lancement d'analyse, suivi par étape via WS | Playwright : upload → job visible |
| M1-5.3 | UI stems | lecteur **wavesurfer.js 7** par stem (solo/mute, régions), badge `absent` | Playwright : mp3 court → 6 lecteurs |
| M1-5.4 | **Test de sortie M1** | E2E CI (repli déterministe) + E2E nightly (vrai Demucs) : upload mp3 → stems écoutables | **critère de sortie M1 vérifié** |

**Ordre interne M1** : WP1.1 → WP1.2 ∥ WP1.3 → WP1.4 → WP1.5.

---

## 5. Jalon M2 — Rythme & transcription

**Objectif** : notes quantifiées par stem, exports MIDI/MusicXML/`.orph`.
**Critère de sortie** : F-mesure onset ≥ 0,70 sur le corpus piano/guitare.

### WP2.0 — Corpus & harnais de métriques (préalable à tout)

| ID | Tâche | Livrables | Acceptation |
|---|---|---|---|
| M2-0.1 | Corpus de test | `modules/transcribe/benchmarks/corpus/` : extraits 10–15 s libres de droits (piano seul, guitare seule, piano+guitare+batterie, piano-voix), avec vérités terrain (MIDI de référence, tempo, accords annotés) ; licences tracées dans `LICENSES.md` | corpus versionné (Git LFS ou téléchargement par hash au setup) **[ADR-000x : hébergement du corpus]** |
| M2-0.2 | Harnais de métriques | `benchmarks/evaluate.py` : F-mesure onset/pitch via `mir_eval` (±50 ms, ±50 cents), justesse tempo ±2 %, export `metrics.json` ; job CI `benchmarks` (nightly + sur demande), **régression > 3 % bloque la fusion** | métriques calculées et comparées à la base historique |

### WP2.1 — Analyse rythmique (SPEC §4.3)

| ID | Tâche | Livrables | Acceptation |
|---|---|---|---|
| M2-1.1 | Interface `BeatTracker` | `Protocol` + repli déterministe `librosa.beat.beat_track` | testable sans modèle |
| M2-1.2 | Impl. `beat_this` | moteur principal beats + downbeats | métriques tempo sur corpus |
| M2-1.3 | Impl. `madmom` (optionnelle) | derrière un extra d'installation, **[ADR : licence madmom]** ; non installée par défaut | activable par config |
| M2-1.4 | `TempoMap`/`TimeSigMap` | tempo par mesure (rubato autorisé), conversion secondes → ticks PPQ 960, sérialisation dans le `.orph` | round-trip ticks↔secondes exact sur fixtures |

### WP2.2 — Transcription par stem (SPEC §4.6)

| ID | Tâche | Livrables | Acceptation |
|---|---|---|---|
| M2-2.1 | Interface `Transcriber` | `transcribe(audio, hints) -> NoteEvent[]` (hints : tempo/beats/tonalité) + repli déterministe (pics CQT seuillés) | contrat testé |
| M2-2.2 | Routeur de stems | mapping stem→moteur configurable, exécution parallèle bornée par la RAM (`peak_ram_mb` du manifeste) | routage correct des 6 stems |
| M2-2.3 | `basic-pitch` (guitar/other) | impl. + post-traitement ; estimation cordes/frettes pour tablature (heuristique position min) | notes + tablature sur corpus guitare |
| M2-2.4 | Piano | hFT-Transformer si licence/poids OK, sinon Onsets & Frames, **repli `basic-pitch`** ; pédale (CC64) extraite si le modèle la fournit | F-mesure piano mesurée |
| M2-2.5 | Bass & vocals (monophonique) | CREPE (ou `librosa.pyin` en repli) → contour f0 → segmentation en notes (hystérésis + onsets) | ligne de basse et mélodie sur corpus |
| M2-2.6 | Batterie | onsets (spectral flux) + classifieur maison MFCC/centroïde/flatness/attaque (scikit-learn GradientBoosting, entraîné sur échantillons libres, modèle versionné) → GM percussion (kick/snare/hats/toms/cymbales) | matrice de confusion sur jeu de validation |

### WP2.3 — Quantification & exports (SPEC §4.7)

| ID | Tâche | Livrables | Acceptation |
|---|---|---|---|
| M2-3.1 | Quantification adaptative | grille 1/16 par défaut, essai 1/12 retenu si erreur quadratique réduite ; force 0→1 paramétrable ; `raw_onset_us` **toujours** conservé ; fusion notes répétées, suppression < 30 ms / vélocité négligeable | propriétés testées (idempotence, force=0 ⇒ identité) |
| M2-3.2 | Notation `music21` | armure + orthographe des altérations selon tonalité ; portée percussion pour batterie ; portée + tablature guitare | MusicXML valide (schéma) |
| M2-3.3 | Exports | writer `.orph` (via contrats), MusicXML, MIDI ; LilyPond → PDF **asynchrone, non bloquant** (job séparé, échec non fatal) | `GET /tracks/{id}/score?format=orph|musicxml|midi` conforme |
| M2-3.4 | API + UI | endpoint score, affichage piano-roll simple (uPlot/canvas) en attendant Verovio (M3), téléchargements | Playwright : analyse → partition téléchargeable |
| M2-3.5 | **Test de sortie M2** | run corpus complet : **F-mesure onset ≥ 0,70 piano/guitare** consignée dans `metrics.json` | seuil atteint en CI benchmarks |

**Ordre interne M2** : WP2.0 → WP2.1 ∥ WP2.2 → WP2.3.

---

## 6. Jalon M3 — Accords & notation

**Objectif** : tonalité, grille d'accords lettrée affichée et corrigeable, rendu de partition.
**Critère de sortie** : grille affichée et corrigeable ; exactitude ≥ 0,65.

### WP3.1 — Tonalité & accords (SPEC §4.4)

| ID | Tâche | Livrables | Acceptation |
|---|---|---|---|
| M3-1.1 | Détection de tonalité | Krumhansl–Schmuckler / Temperley sur chromagramme CQT pondéré durée ; tonalité globale + carte de modulations par section | tonalités correctes sur corpus annoté |
| M3-1.2 | Interface `ChordRecognizer` | `Protocol` + basculement par configuration ; repli déterministe (gabarits sans HMM) | contrat testé |
| M3-1.3 | Reconnaisseur par gabarits + HMM | CQT 36 bins/oct → chroma synchronisé beats (médiane) ; HPSS ou stems harmoniques ; dictionnaire 13 qualités × 12 racines + `N`, gabarits pondérés (fond. > quinte > tierce) ; Viterbi avec transitions favorisant stabilité + mouvements diatoniques ; basse du stem `bass` → inversions `C/E` | exactitude pondérée durée mesurée sur corpus |
| M3-1.4 | Backend `autochord` (optionnel) | impl. alternative derrière l'interface | basculable par config |
| M3-1.5 | Rendu lettré + API | `ChordTrack{start_tick,end_tick,root,quality,bass,confidence}` → `Em`, `G/B`, `Cmaj7`, `D7sus4` ; écriture dans `Score.chords` ; `GET /tracks/{id}/chords` | notation conforme SPEC, round-trip `.orph` |

### WP3.2 — Notation & édition côté UI

| ID | Tâche | Livrables | Acceptation |
|---|---|---|---|
| M3-2.1 | Rendu Verovio | intégration WASM **[ADR : LGPL]**, MusicXML → SVG, synchro lecture (curseur sur wavesurfer/Tone.js) | partition affichée pour chaque piste |
| M3-2.2 | Vue grille d'accords | timeline d'accords au-dessus de la forme d'onde, confiance visualisée (uPlot) | grille lisible et synchronisée |
| M3-2.3 | Éditeur de corrections | édition accord (racine/qualité/basse) et note (pitch/onset/durée) ; `PATCH /tracks/{id}/score` ; **versionnage des corrections** (original conservé, diff stocké) ; ré-export cohérent | Playwright : corriger un accord → persistant après reload |
| M3-2.4 | **Test de sortie M3** | exactitude accords pondérée durée **≥ 0,65** sur corpus + E2E édition | seuils atteints |

---

## 7. Jalon M4 — Instruments (fin du Module 1)

**Objectif** : bibliothèque d'instruments importée, indexée, appariement expliqué par piste.
**Critère de sortie** : top-10 d'instruments par piste avec justification.

### WP4.1 — Format & import (SPEC §7.1–7.2)

| ID | Tâche | Livrables | Acceptation |
|---|---|---|---|
| M4-1.1 | Modèle `.orphinst` | `tools/orph-inst/` (Python) : modèle pydantic du TOML SPEC §7.1, validation, compilation vers `instrument.fbs`, `orph-inst build --profile mcu` (dégradation 2 couches/22 050 Hz/s16) | round-trip TOML↔binaire, profil mcu généré |
| M4-1.2 | Import SFZ | parseur maison (opcodes courants : regions, key/vel ranges, loop, ampeg), `sfizz` comme référence de validation | Salamander/VSCO importés |
| M4-1.3 | Import SF2/SF3 | via `sf2utils` (extraction presets/zones/samples) | FluidR3_GM importé |
| M4-1.4 | Import dossiers bruts | détection hauteur `pyin`, mapping automatique des zones | dossier d'échantillons → `.orphinst` jouable |
| M4-1.5 | Corpus d'amorçage | scripts de récupération (FluidR3_GM, Salamander, VSCO-2 CE, Sonatina, Karoryfer, Philharmonia), **licence vérifiée et stockée** par instrument, `LICENSES.md` à jour | bibliothèque ≥ 100 instruments indexables |

### WP4.2 — Rendu hors-ligne & empreintes (SPEC §7.3, §4.8)

| ID | Tâche | Livrables | Acceptation |
|---|---|---|---|
| M4-2.1 | Rendu offline | `Renderer` `Protocol` : impl. sfizz (SFZ) + FluidSynth (SF2) **[ADR : LGPL — liaison dynamique]** ; grille hauteurs (C2,F2,C3,F3,C4,F4,C5,C6) × dynamiques (pp,mf,ff) × articulations | WAV de rendu par point de grille, cache par hash |
| M4-2.2 | Descripteurs (étage A) | `features/descriptors.py` sur librosa/numpy/scipy **uniquement** (pas d'essentia) : centroïde, étalement, asymétrie, aplatissement, flatness, roll-off, MFCC 20 (μ+σ+Δ), attaque, décroissance, HNR, **inharmonicité**, déviation d'enveloppe, tristimulus, odd/even ; vecteur ~120 d, z-score corpus | valeurs de référence testées sur signaux synthétiques (sinus, dent de scie, bruit) |
| M4-2.3 | Embeddings (étage B) | interface `EmbeddingModel` + impl. PANNs CNN14 (ou OpenL3) ; famille instrumentale via têtes AudioSet ; repli déterministe (hash spectral) pour tests | embeddings 512–2048 d persistés |
| M4-2.4 | Indexation pgvector | migration : tables `instruments`, `instrument_renders`, `fingerprints(vector)` ; centroïde par instrument + empreintes individuelles ; index HNSW cosinus | k-NN < 100 ms sur la bibliothèque d'amorçage |

### WP4.3 — Appariement & gestionnaire

| ID | Tâche | Livrables | Acceptation |
|---|---|---|---|
| M4-3.1 | Fusion & explication | score = `α·cos(embedding) + β·(1−mahalanobis(descripteurs))`, α/β calibrés sur jeu de validation ; **explication = top-5 descripteurs contributifs** en langage naturel | appariements plausibles sur corpus (piano→pianos, guitare acier→acier) |
| M4-3.2 | Re-classement fin | k-NN sur centroïdes puis re-scoring sur les hauteurs effectivement présentes dans la piste | gain mesuré vs centroïde seul |
| M4-3.3 | API instruments | les 6 endpoints SPEC §7.4 (liste/détail/preview mp3/import/reindex/search-by-audio) | tests API |
| M4-3.4 | API matches + UI | `GET /tracks/{id}/matches` (top-10 : id, name, library, score, family, explanation[], preview_url) ; UI : gestionnaire d'instruments (recherche/filtres famille/licence, pré-écoute) + panneau matches par piste avec justifications et pré-écoute comparative | Playwright : analyse → top-10 affiché avec explications |
| M4-3.5 | **Test de sortie M4 / Module 1** | E2E complet : mp3 piano+guitare+batterie → stems + partitions + grille d'accords + top-10 par piste ; **déploiement de validation sur UpCloud** (checklist `deploy/README.md` : DNS, TLS Caddy, sauvegardes pg_dump + rsync blobs, `/metrics`) | Module 1 en production de test |

---

## 8. Jalon M5 — Moteur de son `orphee-core`

**Objectif** : noyau C11 complet, une partition transcrite rejouée avec les instruments appariés.
**Critère de sortie** : lecture d'un `.orph` avec instruments via miniaudio, binding Python, WASM.

**Règles permanentes (SPEC §6.1)** : C11 strict, zéro malloc dans le chemin audio (arena fournie
par l'hôte), libc restreinte, zéro I/O/printf, blocs fixes `ORPHEE_BLOCK_SIZE` (64/128), limites
à la compilation, chemins float32 **et** q31 sous macro avec API identique, endianness-safe,
`-Wall -Wextra -Wpedantic -Werror` sur gcc/clang/arm-none-eabi-gcc — la matrice CI M0-8.2
s'applique à chaque tâche ci-dessous. Doxygen `@realtime safe|unsafe` sur toute fonction publique.

### WP5.1 — Socle noyau

| ID | Tâche | Livrables | Acceptation |
|---|---|---|---|
| M5-1.1 | Arena + API publique | `core/src/arena.c`, `core/include/orphee/orphee.h` (init avec mémoire fournie, process_block, push d'événements) | tests : aucune allocation hors arena (interposition malloc en test) |
| M5-1.2 | `score_reader.c` | lecture zéro-copie `.orph` via flatcc, itération séquentielle des structs `Note`/`ChordEvent` sans indirection | lit les fixtures M0, y compris memory-mappées |
| M5-1.3 | `sequencer.c` | horloge, tempo map (ticks→échantillons), ordonnancement des événements, boucle/section | timing exact vérifié contre calculs de référence |
| M5-1.4 | File SPSC lock-free | `core/src/spsc.c` : file hôte→audio **wait-free**, jamais de mutex | test de stress multithread (côté hôte de test) |

### WP5.2 — Synthèse & traitement

| ID | Tâche | Livrables | Acceptation |
|---|---|---|---|
| M5-2.1 | `voice.c` | allocation de voix, vol (priorité + âge), `ORPHEE_MAX_VOICES` | comportement de vol testé |
| M5-2.2 | `osc.c` | wavetable, BLEP saw/square/tri, bruit | spectres vérifiés (aliasing borné) |
| M5-2.3 | `env.c` + `filter.c` | ADSR (courbes exponentielles tabulées) ; SVF Chamberlin/TPT, ladder, biquad | réponses en fréquence vs référence numpy |
| M5-2.4 | `sampler.c` | interpolation linéaire/Hermite/sinc, boucles + crossfade, résident RAM/flash **ou** streaming disque (préchargement, anneau) | golden-files : rendu d'un `.orphinst` de référence |
| M5-2.5 | `fx_delay.c`, `fx_reverb.c`, `mixer.c` | delay/chorus/flanger ; Freeverb à empreinte configurable ; bus, pan, sends | golden-files |
| M5-2.6 | `midi.c` | parseur MIDI 1.0 sans allocation (running status, sysex ignoré proprement) | corpus de messages piégés |
| M5-2.7 | Chemin q31 | activation `ORPHEE_FIXED_POINT` sur l'ensemble, tables pour `math.h` | **mêmes golden-files** en q31, tolérance élargie (SPEC §9.1) |

### WP5.3 — Golden tests & performance

| ID | Tâche | Livrables | Acceptation |
|---|---|---|---|
| M5-3.1 | Harnais golden-file | rendu de partitions de référence → WAV comparé (tolérance RMS), float32 et q31, exécuté en CI | pipeline de régénération documenté |
| M5-3.2 | Bench | mesure voix simultanées / CPU par bloc sur x86_64 (proxy), rapport en artefact CI | ≥ 128 voix desktop extrapolables |

### WP5.4 — Hôtes du noyau

| ID | Tâche | Livrables | Acceptation |
|---|---|---|---|
| M5-4.1 | Backend miniaudio | `hosts/native/src/audio_miniaudio.c` (vendorisé, MIT) : callback temps réel → `orphee_process_block` | lecture audible d'un `.orph` sur desktop/serveur |
| M5-4.2 | Binding Python | `bindings/python/` cffi : init, chargement score/instruments, rendu offline vers numpy | test : rendu Python == golden C |
| M5-4.3 | `orph-render` | `tools/orph-render/` CLI C : `.orph` + `.orphinst` → WAV offline ; **remplace sfizz/FluidSynth dans l'indexation M4** (re-calcul des empreintes sur le son réel du moteur) | empreintes réindexées, ADR de bascule |
| M5-4.4 | Build WASM | `bindings/wasm/` : clang `--target=wasm32`, AudioWorklet, démo dans l'UI (pré-écoute d'un `.orph` côté client avec l'instrument apparié) | démo navigateur fonctionnelle |
| M5-4.5 | **Test de sortie M5** | E2E : partition transcrite (M2) + instrument apparié (M4) rejoués par `orphee-core` (serveur → flux/preview, navigateur → WASM) | critère de sortie validé |

---

## 9. Jalon M6 — Sortie du serveur (desktop / Raspberry Pi)

**Critère de sortie** : le Pi joue un `.orph` depuis un clavier MIDI, latence < 15 ms.

| ID | Tâche | Livrables | Acceptation |
|---|---|---|---|
| M6-1.1 | Hôte natif C | `hosts/native/` : chargement kernel-like statique (registry compilé), lecture `.orph`/`.orphinst` locaux, config fichier | tourne sur desktop Linux |
| M6-1.2 | MIDI in | RtMidi (desktop), ALSA seq (Pi) → file SPSC du noyau | notes jouées en direct |
| M6-1.3 | Build Pi | cross-compil aarch64 en CI (déjà M0-8.2), packaging (deb ou tar + systemd user unit), doc d'installation | binaire ARM64 exécutable sur Pi 4 |
| M6-1.4 | Latence | mesure boucle (MIDI in → sortie ALSA), tuning périodes/buffers ; JACK optionnel | **< 15 ms mesuré**, ≥ 32 voix |
| M6-1.5 | Profils dégradés | `orph-inst build --profile sbc` consommé par l'hôte (RAM bornée) | instruments studio jouables sur Pi |

---

## 10. Jalon M7 — Embarqué (Teensy 4.1)

**Critère de sortie** : 16 voix polyphoniques, latence < 6 ms, depuis un clavier construit à la main.

| ID | Tâche | Livrables | Acceptation |
|---|---|---|---|
| M7-1.1 | Projet PlatformIO | `hosts/firmware/teensy41/` : build du noyau (artefact flatcc figé committé ici, seul endroit où le généré est versionné — SPEC §3.2) | compile et flashe |
| M7-1.2 | Audio I²S | sortie I²S + DMA double buffer (audio shield), `ORPHEE_BLOCK_SIZE=64` | son propre à 44,1 kHz |
| M7-1.3 | Stockage | échantillons `.orphinst` profil mcu sur microSD, chargement en PSRAM au boot | instrument 2 couches chargé |
| M7-1.4 | Entrées physiques | scan matrice GPIO clavier/pads (anti-rebond, vélocité par temps de course si 2 contacts), USB-MIDI device | événements notes fiables |
| M7-1.5 | Lecture `.orph` | séquenceur embarqué lisant une partition depuis la flash/SD (zéro-copie) | morceau transcrit par le Module 1 joué sur Teensy |
| M7-1.6 | **Test de sortie M7** | mesure latence scope (contact → sortie audio) **< 6 ms**, 16 voix sans glitch | critère validé, rapport dans le repo |

---

## 11. Chantiers transversaux (permanents)

| Chantier | Contenu | Quand |
|---|---|---|
| Sécurité | validation uploads (taille/MIME/nom), sandbox ffmpeg (rlimits, worker sans réseau sortant), rate limiting, secrets par env uniquement | dès M1, revue à chaque jalon |
| Observabilité | structlog JSON partout, `/metrics` enrichi (durée par étape de pipeline, profondeur de file, taux d'échec), dashboards Grafana optionnels | M1 puis continu |
| Licences | `LICENSES.md` à chaque dépendance/modèle/bibliothèque d'échantillons ; ADR pour tout copyleft fort (Verovio, FluidSynth, madmom, essentia interdit par défaut) | continu, bloquant en revue |
| Docs | README par module (rôle, E/S, cibles, test isolé), Doxygen noyau, `deploy/README.md` UpCloud, changelog SemVer par paquet | continu |
| ADR | tout choix structurant hors SPEC ; tout point de la SPEC irréalisable est **signalé**, jamais contourné (SPEC §14.8) | continu |
| Benchmarks | `metrics.json` historisé, job nightly, régression > 3 % bloquante | dès M2 |

---

## 12. Registre des risques et parades

| # | Risque | Impact | Parade planifiée |
|---|---|---|---|
| R1 | Demucs CPU trop lent (3–6× temps réel) sur 8 vCPU | files saturées | cache par étape (M1-3.2), profil `--fast`, limite durée 15 min, workers ×N, plan GPU documenté |
| R2 | Qualité `htdemucs_6s` décevante sur guitare/piano | partitions bruitées | interface `SourceSeparator` (M1-4.1) → BS-RoFormer/Open-Unmix branchables sans toucher au pipeline ; détection de présence |
| R3 | Licences modèles MIR (poids CC-BY-NC, madmom) | blocage commercial | ADR-0001 licence projet en M0 ; moteurs optionnels derrière extras ; replis permissifs (basic-pitch Apache-2.0, librosa) toujours présents |
| R4 | Dérive de portabilité du noyau | cœur du projet compromis | matrice arm-none-eabi en CI dès M0 (M0-8.2), bloquante ; rapport taille/RAM à chaque PR |
| R5 | Schémas FlatBuffers mal figés en M0 | migrations douloureuses partout | revue dédiée des schémas avant M0-8.6 ; champs optionnels uniquement ensuite ; job `contracts-compat` |
| R6 | Image worker trop lourde (torch + modèles) | disque 160 Go saturé | modèles au build mais volume `models/` partagé, nettoyage des couches, suivi de taille en CI docker-build |
| R7 | hFT-Transformer indisponible/licence floue | transcription piano affaiblie | ordre de repli spécifié : Onsets & Frames → basic-pitch (M2-2.4) |
| R8 | q31 introduit tard = refonte | chemin fixe irréaliste | API duale float/q31 posée dès M5-1.1, golden tests duaux dès M5-3.1 |
| R9 | Corpus de test aux droits flous | CI non redistribuable | corpus généré/libre uniquement, licences tracées, téléchargement par hash si non redistribuable |
| R10 | React 19/Tailwind 4 instables | churn UI | versions verrouillées M0, montées en version par PR dédiées |

---

## 13. Séquence de PR proposée (fil d'exécution)

M0 : `chore: bootstrap monorepo` → `feat(contracts): score+companion schemas` →
`feat(contracts): codegen + compat lock` → `feat(orph-compile): toml→orph + validate` →
`feat(orph-compile): decompile + to-midi + profile mcu` → `feat(kernel): manifest+registry+bus` →
`feat(api): skeleton+db+auth` ∥ `feat(ui): skeleton` → `feat(deploy): compose+caddy+systemd` →
`ci: full matrix + roundtrip gate` *(sortie M0)*

M1 : `feat(storage): blobstore+migrations` → `feat(decode): ffprobe+ffmpeg sandbox` →
`feat(jobs): queue+pipeline cache+ws` → `feat(separate): interface+demucs+presence` →
`feat(api/ui): upload+stems` *(sortie M1)*

M2 : `feat(bench): corpus+harness` → `feat(rhythm): trackers+tempomap` →
`feat(transcribe): router+engines` → `feat(quantize): adaptive+music21+exports` *(sortie M2)*

M3 : `feat(tonal): key+chords hmm` → `feat(ui): verovio+chordgrid` → `feat(edit): corrections+versioning` *(sortie M3)*

M4 : `feat(orphinst): model+builders` → `feat(import): sfz+sf2+raw` → `feat(render): offline` →
`feat(features): descriptors+embeddings` → `feat(match): pgvector+fusion+explain` →
`feat(ui): instrument manager+matches` → `chore(deploy): production validation` *(sortie M4 — Module 1 livré)*

M5 → M7 : suivant les WP 5.x → 7.x dans l'ordre des tableaux.

---

## 14. Points nécessitant une décision utilisateur (à trancher tôt)

1. **Licence du projet** (ADR-0001) — conditionne madmom, Verovio, FluidSynth, corpus. Proposition
   par défaut : noyau + formats sous MIT/Apache-2.0, modules serveur sous AGPL possible si usage
   non commercial ; à confirmer.
2. **Nom de domaine + e-mail** pour Caddy/TLS au moment du déploiement M4-3.5.
3. **Hébergement du corpus de test** (LFS vs stockage externe) — coût/limites GitHub.
4. **Budget GPU** éventuel si le débit Demucs devient bloquant (R1).
