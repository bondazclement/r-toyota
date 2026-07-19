"""Registry : découverte des modules, éligibilité par cible, résolution de capacités.

Le kernel refuse de charger un module dont la cible courante n'est pas dans
`targets` (SPEC §2.1). La résolution ordonne les modules éligibles selon le
graphe requires → provides (ordre topologique déterministe).
"""

from __future__ import annotations

from dataclasses import dataclass
from graphlib import CycleError, TopologicalSorter
from pathlib import Path

from orphee_kernel.manifest import ModuleManifest, load_manifest
from orphee_kernel.targets import Target


class KernelError(Exception):
    """Erreur de découverte ou de résolution de modules."""


@dataclass(frozen=True)
class DiscoveredModule:
    manifest: ModuleManifest
    path: Path

    @property
    def id(self) -> str:
        return self.manifest.id


class Registry:
    """Registre des modules pour une cible d'exécution donnée."""

    def __init__(self, target: Target) -> None:
        self.target = target
        self._modules: dict[str, DiscoveredModule] = {}

    def register(self, manifest: ModuleManifest, path: Path) -> None:
        """Enregistre un module ; refuse doublon d'id et cible non supportée."""
        if not manifest.supports(self.target):
            raise KernelError(
                f"module {manifest.id} : cible {self.target} non supportée "
                f"(targets = {[str(t) for t in manifest.module.targets]})"
            )
        if manifest.id in self._modules:
            raise KernelError(f"module {manifest.id} : id déjà enregistré")
        self._modules[manifest.id] = DiscoveredModule(manifest=manifest, path=path)

    def discover(self, modules_dir: Path) -> list[str]:
        """Parcourt `modules_dir/*/module.toml` et enregistre les modules éligibles.

        Les modules dont la cible courante n'est pas supportée sont ignorés
        (et retournés pour information) ; un manifeste invalide est une erreur.
        """
        skipped: list[str] = []
        for manifest_path in sorted(modules_dir.glob("*/module.toml")):
            manifest = load_manifest(manifest_path)
            if not manifest.supports(self.target):
                skipped.append(manifest.id)
                continue
            self.register(manifest, manifest_path.parent)
        return skipped

    def get(self, module_id: str) -> DiscoveredModule:
        try:
            return self._modules[module_id]
        except KeyError as exc:
            raise KernelError(f"module inconnu : {module_id}") from exc

    def providers(self) -> dict[str, str]:
        """Capacité → id du module fournisseur ; refuse les doublons."""
        providers: dict[str, str] = {}
        for module in self._modules.values():
            for cap in module.manifest.capabilities.provides:
                if cap in providers:
                    raise KernelError(f"capacité {cap} fournie par {providers[cap]} et {module.id}")
                providers[cap] = module.id
        return providers

    def resolve(self) -> list[DiscoveredModule]:
        """Ordre de chargement topologique (dépendances d'abord), déterministe.

        Les capacités `requires` absentes du registre sont des dépendances
        externes de l'hôte (ex. storage.blob) : elles sont ignorées ici, l'hôte
        les vérifie via `external_requirements()`.
        """
        providers = self.providers()
        graph: dict[str, set[str]] = {}
        for module in self._modules.values():
            deps = {
                providers[cap] for cap in module.manifest.capabilities.requires if cap in providers
            }
            graph[module.id] = deps

        sorter: TopologicalSorter[str] = TopologicalSorter(graph)
        try:
            order: list[str] = []
            sorter.prepare()
            while sorter.is_active():
                ready = sorted(sorter.get_ready())
                order.extend(ready)
                sorter.done(*ready)
        except CycleError as exc:
            raise KernelError(f"cycle de dépendances entre modules : {exc.args[1]}") from exc
        return [self._modules[module_id] for module_id in order]

    def external_requirements(self) -> set[str]:
        """Capacités requises par les modules mais fournies par aucun d'eux."""
        providers = self.providers()
        return {
            cap
            for module in self._modules.values()
            for cap in module.manifest.capabilities.requires
            if cap not in providers
        }
