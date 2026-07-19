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
| argon2-cffi | ≥ 23 | MIT | hachage de mots de passe |
| tomli-w | ≥ 1.0 | MIT | écriture TOML (fixtures, orph-inst) |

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
| Verovio | LGPL-2.1 | ADR à l'introduction (M3) |
| FluidSynth | LGPL-2.1 | ADR à l'introduction (M4), liaison dynamique |
| Poids de modèles MIR | variable (souvent CC-BY-NC) | vérifier modèle par modèle (M1+) |
| Bibliothèques d'échantillons | variable | licence stockée par instrument dans `.orphinst` (M4) |
