# Contrats Orphée

Les schémas FlatBuffers de `schemas/` sont la **source de vérité unique** des données qui
traversent les couches (SPEC §3.2). Le code généré n'est jamais commité : il est produit
par `generate.py` (Python/TS) et par CMake via flatcc (C).

```
schemas/*.fbs          schémas (gel contrôlé par check_compat.py)
schemas/.lock/         instantané commité — verrou de compatibilité
fixtures/*.orph.toml   partitions de référence pour les tests round-trip
toolchain/             flatc épinglé (build-flatc.sh, VERSION)
generate.py            codegen Python + TS
check_compat.py        garde-fou : check en CI, update volontaire en PR
ts/                    paquet npm @orphee/contracts (re-export du généré + tests)
```

## Le format miroir TOML de `.orph`

Le binaire `.orph` (FlatBuffers, zéro-copie) a un miroir texte TOML pour l'édition
humaine et le diff Git (SPEC §5.1). `orph-compile` convertit dans les deux sens.
Les fixtures de `fixtures/` font foi ; référence complète :

### `[score]` (obligatoire)

| Clé | Type | Contrainte |
|---|---|---|
| `format_version` | entier | = 1 |
| `ppq` | entier | = 960 |
| `title` | chaîne | optionnel |

### `[[tempo]]` (au moins un, ticks strictement croissants, premier à 0)

`tick` + **exactement un** de : `micros_per_quarter` (entier, canonique) ou `bpm`
(flottant, converti en `round(60 000 000 / bpm)`). La décompilation émet toujours
`micros_per_quarter`.

### `[[time_signature]]`, `[[key]]` (optionnels, premiers points à 0, croissants)

- `time_signature` : `tick`, `numerator` (1-255), `denominator` (1-255 ; puissance de
  deux exigée à l'export MIDI).
- `key` : `tick`, `tonic` (lettre `C`…`B`, dièses `#` / bémols `b` acceptés en entrée,
  dièses canoniques en sortie), `mode` = `"major"` | `"minor"`.

### `[[track]]`

`id` (unique, 0-65535), `name` (optionnel), `kind` = `pitched` | `percussion` |
`chord` | `automation`. Table optionnelle `[track.instrument]` : `id`
(optionnel), `program` (0-127, défaut 0), `bank` (0-16383, défaut 0) — plages
vérifiées aussi côté binaire par `--validate`.

`[[track.note]]` — triées par tick croissant :

| Clé | Contrainte | Défaut |
|---|---|---|
| `tick` | uint32 | obligatoire |
| `duration` | uint32 > 0 | obligatoire |
| `pitch` | 0-127 (MIDI) | obligatoire |
| `velocity` | 1-127 | obligatoire |
| `channel` | 0-15 | 0 |
| `articulation` | `none`, `staccato`, `legato`, `accent`, `tenuto`, `marcato`, `palm_mute`, `ghost` | `none` |
| `raw_onset_us` | uint32, timing brut pré-quantification, jamais détruit | 0 |
| `confidence` | 0-255 (255 = saisie manuelle) | 255 |

`[[track.control]]` — triés par tick : `tick`, `kind` = `cc` | `pitch_bend` |
`channel_pressure` | `poly_pressure`, `number` (0-127, requis pour `cc`/`poly_pressure`),
`value` (0-127 ; 0-16383 pour `pitch_bend`, 8192 = centre).

### `[[chord]]` — triés par tick

`tick`, `duration` > 0, `quality` ∈ `N`, `maj`, `min`, `dim`, `aug`, `sus2`, `sus4`,
`7`, `maj7`, `min7`, `min7b5`, `6`, `min6`, `add9` ; `root` (lettre, obligatoire sauf
`N`) ; `bass` (lettre, optionnel = pas d'inversion, noté `G/B`) ; `confidence` (défaut 255).
Pour `N`, `root` et `bass` sont **interdits** (binaire : root = 0, bass = 255 exigés).

### `[[marker]]`, `[provenance]` (optionnels)

- `marker` : `tick`, `label` (optionnel).
- `provenance` : `generator`, `generator_version`, `source_hash`, `created_unix`
  (≤ 2^53−1, pour rester exact chez les lecteurs JS), et
  `[[provenance.module]]` : `name`, `version`.

### Invariants supplémentaires vérifiés par `--validate`

`tick + duration` ne déborde jamais `uint32` (notes et accords) ; toutes les
valeurs d'enum sont dans leur plage ; le premier point de `key` (comme de
`time_signature`) est au tick 0.

## Garanties round-trip

- `compile(decompile(x.orph))` est **identique octet à octet** à `x.orph` (le builder
  élide les valeurs par défaut des deux côtés) — testé en C et en CI.
- Un binaire produit par `orph-compile` est relu à l'identique par les lecteurs C
  (flatcc), Python (`orphee_contracts`) et TS (`@orphee/contracts`) — job CI
  `m0-roundtrip`.
