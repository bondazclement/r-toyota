# orph-compile — CLI du format `.orph` (SPEC §5.3)

**Ce qu'il fait** : convertit le miroir TOML (édition humaine, diff Git) vers
le binaire FlatBuffers `.orph` (runtime, zéro-copie) et inversement ; valide ;
exporte en MIDI ; élague pour cible MCU.

```
orph-compile score.toml -o score.orph          compilation (validée)
orph-compile --decompile score.orph -o score.toml
orph-compile --validate score.orph
orph-compile --to-midi score.orph -o score.mid  SMF type 1, PPQ 960
orph-compile --profile mcu score.orph -o out.orph   rapport JSON sur stdout
```

**Entrées / sorties** : format documenté dans `contracts/README.md` (le TOML)
et `contracts/schemas/score.fbs` (le binaire, normatif).

**Garanties** :

- `orphc_validate_buffer` (validate.c) est l'unique source de vérité des
  règles sémantiques du binaire ; tout binaire accepté est décompilable et le
  résultat recompilé est **identique octet à octet** ;
- toute entrée hostile (TOML malformé, binaire forgé) produit une erreur
  structurée, jamais un crash (testé sur buffers forgés).

**Cibles** : outil hôte (desktop/serveur/CI). Non compilé en croisé — voir
`CMakeLists.txt` racine.

**Tester isolément** :

```sh
cmake -B build && cmake --build build -j
ctest --test-dir build -R tools.orph_compile --output-on-failure
```

Architecture : `orphc_lib` (compile/decompile/validate/midi/profile/names) +
`main.c` (CLI). TOML parsé par tomlc99 (vendorisé), FlatBuffers par flatcc.
