# Orphée

Suite d'outils musicaux **modulaires** : transcription automatique, gestion d'instruments,
moteur de son universel. La web app n'est qu'un hôte parmi d'autres — le même noyau vise
`server`, `desktop`, `sbc` (Raspberry Pi), `mcu` (Teensy 4.1) et `wasm`.

Documents de référence :

- [`SPEC.md`](SPEC.md) — spécification technique **normative** (v0.1).
- [`PLAN.md`](PLAN.md) — plan de développement détaillé, jalon par jalon.
- [`ADR/`](ADR/) — décisions d'architecture.
- [`LICENSES.md`](LICENSES.md) — inventaire des licences des dépendances.

## Les trois artefacts universels

| Artefact | Rôle | Où |
|---|---|---|
| Format `.orph` | partition / table de composition (FlatBuffers + miroir TOML) | `contracts/schemas/score.fbs` |
| `orphee-core` | moteur de son C11 sans allocation dynamique | `core/` |
| Format `.orphinst` | description d'instrument | `contracts/schemas/instrument.fbs` |

Tout le reste (analyse MIR, IA, UI, base de données) est hôte-spécifique.

## Arborescence

```
contracts/   schémas FlatBuffers (source de vérité) + codegen + verrou de compatibilité
core/        orphee-core (C11, cible arm-none-eabi vérifiée en CI dès M0)
tools/       orph-compile (C), orph-render (C, M5), orph-inst (Python, M4)
kernel/      kernel Python : manifestes de modules, registry, bus de messages
modules/     modules métier (transcribe, instruments, template-python)
hosts/       hôtes : web (FastAPI + React), native (C), firmware (Teensy 4.1)
bindings/    bindings du noyau et des contrats (Python cffi, WASM)
deploy/      Docker Compose, Caddy, systemd — déploiement UpCloud
```

## Démarrage rapide (développement)

Prérequis : CMake ≥ 3.25, gcc ou clang, Python 3.12 + [uv](https://docs.astral.sh/uv/),
Node 22 + pnpm 10. `flatc` v24.3.25 est construit par script (voir ci-dessous),
`flatcc` est récupéré par CMake.

```sh
# 1. Outillage flatc épinglé (une fois ; mis en cache)
contracts/toolchain/build-flatc.sh

# 2. Génération du code des contrats (Python + TS)
python3 contracts/generate.py

# 3. C : orph-compile + noyau + tests
cmake -B build && cmake --build build -j && ctest --test-dir build --output-on-failure

# 4. Python : kernel, contrats, API
uv sync --all-packages && uv run pytest

# 5. TypeScript : contrats + UI
pnpm install && pnpm -r test && pnpm -r build
```

Round-trip de référence (critère de sortie M0) :

```sh
./build/tools/orph-compile/orph-compile contracts/fixtures/full.orph.toml -o /tmp/full.orph
./build/tools/orph-compile/orph-compile --validate /tmp/full.orph
uv run pytest bindings/python/tests -k roundtrip
pnpm --filter @orphee/contracts test
```

## État d'avancement

- [x] **M0 — Fondations** : contrats figés, `orph-compile`, kernel, squelettes web, CI, compose.
- [x] **M1 — Ingestion & séparation** : décodage FFmpeg large, BlobStore blake3, jobs, séparation 6 stems (Demucs serveur / repli déterministe), lecteurs de stems
- [x] **M2 — Rythme & transcription** : beats/tempo, transcription routée par stem (basic-pitch/pYIN/onsets), quantification adaptative, exports .orph + MusicXML + MIDI — F-mesure 0,90 (piano) / 0,82 (guitare)
- [x] **M3 — Accords & notation** : tonalité (Krumhansl–Schmuckler), grille d'accords lettrée (gabarits + Viterbi, inversions par la basse), accords dans `.orph`/MusicXML, éditeur de corrections, gravure Verovio (ADR-0005) — exactitude accords 0,78 (seuil 0,65)
- [x] **M4 — Instruments (fin du Module 1)** : format `.orphinst` (orph-inst, profil mcu), imports SFZ/SF2 (parseur maison)/dossiers, corpus FluidR3_GM (188 presets), rendu hors-ligne + descripteurs ~112 d + embeddings, index pgvector (k-NN < 100 ms), top-10 par piste **expliqué**, gestionnaire d'instruments dans l'UI
- [ ] M5 — Moteur de son
- [ ] M6 — Desktop / Raspberry Pi
- [ ] M7 — Embarqué (Teensy 4.1)
