# orphee.template — gabarit de module Python

**Ce qu'il fait** : renvoie son entrée (`example.echo`) et publie un événement
`example.echoed` sur le bus. Sert de point de départ pour tout nouveau module.

**Entrées / sorties** : `text: str` → `echo: str` (voir `module.toml`).

**Cibles** : `server`, `desktop`.

**Tester isolément** :

```sh
uv run pytest modules/template-python/tests
```

## Créer un nouveau module

1. Copier ce répertoire vers `modules/<nom>/`, renommer le paquet Python.
2. Adapter `module.toml` (id `orphee.<nom>`, capacités, cibles, ressources) —
   le kernel refuse un module dont la cible courante n'est pas dans `targets`.
3. Écrire le module contre les interfaces de `orphee_kernel` (bus, contrats),
   **jamais** contre un transport (SPEC §2.2).
4. Documenter ici : rôle, entrées/sorties, cibles, test isolé (SPEC §14.7).
5. Ajouter toute nouvelle dépendance à `LICENSES.md` dans le même commit.
