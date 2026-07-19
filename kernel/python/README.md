# orphee-kernel — kernel Python d'Orphée

**Ce qu'il fait** (SPEC §2) : charge et valide les manifestes `module.toml`,
tient le registre des modules pour une cible d'exécution donnée (refus des
modules dont la cible courante n'est pas dans `targets`, résolution
topologique des capacités `requires` → `provides`), et fournit le bus de
messages derrière l'interface `Transport` (un `typing.Protocol`, SPEC §14.4)
avec l'implémentation in-process `InProcessBus`.

**Entrées / sorties** : manifestes TOML (`modules/*/module.toml`) → ordre de
chargement (`Registry.resolve()`) et capacités externes attendues de l'hôte
(`external_requirements()`) ; événements `Event` (miroir de
`contracts/schemas/event.fbs`) publiés/consommés sur le bus.

**Cibles** : `server`, `desktop` (Python). Le kernel MCU est une table de
vtables statique (SPEC §2.2), hors de ce paquet.

**Tester isolément** :

```sh
uv run pytest kernel/python/tests
```

Les modules s'écrivent contre les interfaces de ce paquet, jamais contre un
transport (SPEC §2.2) — voir `modules/template-python/` pour le gabarit.
