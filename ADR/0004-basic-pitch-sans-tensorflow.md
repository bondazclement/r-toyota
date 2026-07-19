# ADR-0004 — basic-pitch via ONNX, TensorFlow exclu de la résolution

- **Statut** : acceptée
- **Date** : 2026-07-19
- **Références SPEC** : §4.6, §12

## Contexte

`basic-pitch` (moteur guitar/other/piano-repli, Apache-2.0) déclare
`tensorflow` en dépendance sur Linux, sans wheel CPython 3.12 — l'installation
échoue. Or le modèle est fourni en ONNX et `onnxruntime` suffit à l'inférence
(vérifié : F-mesure 0,89 sur le corpus piano).

## Options considérées

1. Rétrograder Python à 3.11 — à rebours de SPEC §3.1 (3.12) et de tout le repo.
2. Installer TF (~600 Mo) via nightly/cp312 non officiels — fragile, lourd.
3. **Retirer tensorflow de la résolution** (`tool.uv.override-dependencies`
   avec marqueur impossible) et fournir `onnxruntime` explicitement.

## Décision

Option 3. Overrides dans le pyproject racine (`tensorflow`,
`tensorflow-macos`), `onnxruntime`/`pretty_midi`/`setuptools<81` déclarés par
`orphee-transcribe`. Épinglage `basic-pitch==0.4.0`.

## Conséquences

- Toute montée de version de basic-pitch doit re-vérifier le chemin ONNX
  (le benchmark M2 `test_metrics.py` le fait automatiquement).
- Si un futur module exige réellement TensorFlow, l'override devra être
  retiré et cette ADR révisée.
