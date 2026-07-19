# Inventaire des licences

> Obligatoire (SPEC §12) : toute dépendance, modèle ML ou bibliothèque d'échantillons est
> listée ici **dans le commit qui l'introduit**. Copyleft fort ⇒ ADR préalable.
> Licence du projet : Apache-2.0 (voir `ADR/0001-licence-projet.md`, statut : proposée).

## Outils de build & codegen

| Dépendance | Version | Licence | Usage | Notes |
|---|---|---|---|---|
| FlatBuffers (`flatc`) | 24.3.25 (épinglée) | Apache-2.0 | codegen Python/TS des contrats | construit depuis les sources, `contracts/toolchain/build-flatc.sh` |
| flatcc | v0.6.1 (épinglée) | Apache-2.0 | codegen + runtime C des contrats | CMake FetchContent |
| tomlc99 | vendorisé | MIT | parseur TOML de `orph-compile` | `tools/orph-compile/vendor/tomlc99/` |
| CMake, gcc, clang, arm-none-eabi-gcc | système | — | build C | outillage, non distribué |
| uv, ruff, mypy, pytest | dev | MIT/Apache-2.0 | outillage Python | non distribués |
| pytest-asyncio, pytest-cov | dev | Apache-2.0 / MIT | tests async, couverture | non distribués |
| httpx | dev | BSD-3-Clause | client de test API | non distribué |
| Vite, Vitest, ESLint, TypeScript | dev | MIT/Apache-2.0 | outillage TS | non distribués |
| typescript-eslint, @eslint/js | dev | MIT | lint TS | non distribués |
| @testing-library/* (react, user-event, jest-dom) | dev | MIT | tests UI | non distribués |
| jsdom | dev | MIT | DOM de test | non distribué |

## Runtime Python

| Dépendance | Version | Licence | Usage |
|---|---|---|---|
| flatbuffers (PyPI) | 24.3.25 | Apache-2.0 | runtime contrats Python |
| fastapi | ≥ 0.115 | MIT | API HTTP |
| uvicorn | ≥ 0.30 | BSD-3-Clause | serveur ASGI |
| pydantic / pydantic-settings | ≥ 2.8 | MIT | validation, configuration |
| SQLAlchemy | ≥ 2.0 | MIT | ORM |
| alembic | ≥ 1.13 | MIT | migrations |
| asyncpg | ≥ 0.29 | Apache-2.0 | driver PostgreSQL |
| structlog | ≥ 24 | MIT/Apache-2.0 | journalisation JSON |
| prometheus-client | ≥ 0.20 | Apache-2.0 | métriques |
| PyJWT | ≥ 2.8 | MIT | jetons d'authentification |
| tomli-w | ≥ 1.0 | MIT | écriture TOML (fixtures, orph-inst) |
| python-multipart | ≥ 0.0.9 | Apache-2.0 | uploads multipart FastAPI |
| blake3 | ≥ 0.4 | CC0-1.0 / Apache-2.0 | adressage par contenu du BlobStore |
| numpy | ≥ 1.26 | BSD-3-Clause | traitement du signal |
| scipy | ≥ 1.13 | BSD-3-Clause | filtres (séparateur de repli) |
| soundfile (+ libsndfile) | ≥ 0.12 | BSD-3-Clause (libsndfile : LGPL-2.1, liaison dynamique) | lecture/écriture WAV & FLAC |
| pyloudnorm | ≥ 0.1.1 | MIT | mesure LUFS (ITU-R BS.1770) |
| tinytag | ≥ 2.0 | MIT | lecture de tags (ADR-0003 — remplace mutagen GPL) |
| rq / redis (client) | ≥ 1.16 / ≥ 5.0 | BSD-3-Clause / MIT | file de jobs (extra `rq`) |
| demucs | ≥ 4.0 (extra) | MIT | séparation de sources (serveur) — poids htdemucs* : MIT |
| torch | ≥ 2.2 (extra) | BSD-3-Clause | runtime de demucs |
| ffmpeg / ffprobe | binaire système | LGPL-2.1+/GPL selon build | décodage (sous-processus, non lié) |
| librosa | ≥ 0.10 | ISC | rythme, pYIN, onsets, features |
| basic-pitch | 0.4.0 | Apache-2.0 | transcription polyphonique (ONNX, sans TF — ADR-0004) |
| onnxruntime | ≥ 1.17 | MIT | runtime du modèle basic-pitch |
| pretty_midi | ≥ 0.2.10 | MIT | manipulation MIDI (basic-pitch, corpus) |
| music21 | ≥ 9.1 | BSD-3-Clause | notation, exports MusicXML/MIDI |
| mir_eval | ≥ 0.7 (dev) | MIT | métriques de transcription (benchmarks) |
| pgvector (client Python) | ≥ 0.5 | MIT | colonnes vector SQLAlchemy (empreintes M4) |
| fluidsynth (binaire) | système | LGPL-2.1 (sous-processus, non lié) | rendu hors-ligne SF2 (M4) + corpus de test M2 |
| FluidR3_GM (soundfont) | paquet Debian | MIT | corpus d'amorçage d'instruments (M4-1.5) |
| resampy / numba / llvmlite | transitives | ISC / BSD-2-Clause | rééchantillonnage, JIT librosa |
| setuptools (<81) | runtime | MIT | pkg_resources requis par resampy |
| fluidsynth + fluid-soundfont-gm | binaires système (dev/CI) | LGPL-2.1 / MIT | rendu du corpus de test M2 (sous-processus) |

## Runtime TypeScript

| Dépendance | Version | Licence | Usage |
|---|---|---|---|
| flatbuffers (npm) | 24.3.25 | Apache-2.0 | runtime contrats TS |
| react / react-dom | 19.x | MIT | UI |
| @tanstack/react-query | 5.x | MIT | état serveur |
| zustand | 5.x | MIT | état client |
| tailwindcss | 4.x | MIT | styles |
| @radix-ui/* | 1.x/2.x | MIT | primitives UI |
| react-router-dom | 7.x | MIT | routage |
| wavesurfer.js | 7.x | BSD-3-Clause | formes d'onde / lecteur de stems |
| @fontsource-variable/fraunces | 5.x | OFL-1.1 (police) / MIT (paquet) | titrage (DA) |
| @fontsource-variable/inter | 5.x | OFL-1.1 (police) / MIT (paquet) | texte d'interface (DA) |
| verovio | 6.2.0 | LGPL-3.0-or-later (⚠ copyleft faible — ADR-0005) | gravure de partition (WASM, chargé dynamiquement, non modifié) |

## Infrastructure

| Dépendance | Version | Licence | Usage |
|---|---|---|---|
| PostgreSQL | 16 | PostgreSQL License | base de données |
| pgvector | 0.7+ | PostgreSQL License | similarité vectorielle (M4) |
| Redis | 7 | RSALv2/SSPLv1 (⚠ non-OSI) | file de jobs — usage interne uniquement, non distribué ; réévaluer Valkey (BSD) si distribution |
| Caddy | 2 | Apache-2.0 | reverse proxy / TLS |
| Docker / Compose | — | Apache-2.0 | conteneurisation |

## Points de vigilance connus (SPEC §12) — à trancher avant introduction

| Candidat | Licence | Statut |
|---|---|---|
| essentia | AGPL-3.0 | **interdit par défaut** ; ADR obligatoire |
| madmom | BY-NC-SA (restrictions) | optionnel derrière extra, ADR avant activation (M2) |
| Verovio | LGPL-2.1 | **tranché** : introduit en M3 (ADR-0005) |
| FluidSynth | LGPL-2.1 | **tranché** : sous-processus (binaire système), jamais lié (M4, ADR-0006) |
| sf2utils | GPL-3.0+ | **écarté** (copyleft fort) : parseur SF2 maison `sf2parse.py` (M4, ADR-0006) |
| sfizz | BSD-2-Clause (lib) | indisponible en paquet/wheel : sampler maison, branchable derrière `Renderer` (ADR-0006) |
| Poids PANNs / OpenL3 | variable (Apache-2.0 / poids CC) | non embarqués ; `EmbeddingModel` branchable, repli déterministe (ADR-0006) |
| Poids de modèles MIR | variable (souvent CC-BY-NC) | vérifier modèle par modèle (M1+) |
| Bibliothèques d'échantillons | variable | licence stockée par instrument dans `.orphinst` (M4) |
