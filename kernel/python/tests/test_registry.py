"""Tests du registry : éligibilité par cible, résolution de capacités."""

from pathlib import Path

import pytest
from orphee_kernel.registry import KernelError, Registry
from orphee_kernel.targets import Target

REPO_MODULES = Path(__file__).resolve().parents[3] / "modules"


def make_module(
    modules_dir: Path,
    name: str,
    *,
    targets: str = '["server"]',
    provides: str = "[]",
    requires: str = "[]",
) -> None:
    module_dir = modules_dir / name
    module_dir.mkdir(parents=True)
    (module_dir / "module.toml").write_text(
        f"""
[module]
id = "orphee.{name}"
version = "0.1.0"
runtime = "python"
targets = {targets}
description = "test"

[capabilities]
provides = {provides}
requires = {requires}
""",
        encoding="utf-8",
    )


def test_discover_skips_wrong_target(tmp_path: Path) -> None:
    make_module(tmp_path, "srv", targets='["server"]')
    make_module(tmp_path, "embedded", targets='["mcu"]')

    registry = Registry(Target.SERVER)
    skipped = registry.discover(tmp_path)
    assert skipped == ["orphee.embedded"]
    assert registry.get("orphee.srv").id == "orphee.srv"
    with pytest.raises(KernelError, match="module inconnu"):
        registry.get("orphee.embedded")


def test_register_refuses_wrong_target(tmp_path: Path) -> None:
    make_module(tmp_path, "embedded", targets='["mcu"]')
    registry = Registry(Target.SERVER)
    from orphee_kernel.manifest import load_manifest

    manifest = load_manifest(tmp_path / "embedded" / "module.toml")
    with pytest.raises(KernelError, match="cible server non supportée"):
        registry.register(manifest, tmp_path / "embedded")


def test_resolve_topological_order(tmp_path: Path) -> None:
    make_module(tmp_path, "store", provides='["storage.blob"]')
    make_module(tmp_path, "analyze", requires='["storage.blob"]', provides='["analysis.x"]')
    make_module(tmp_path, "ui_mod", requires='["analysis.x"]')

    registry = Registry(Target.SERVER)
    registry.discover(tmp_path)
    order = [m.id for m in registry.resolve()]
    assert order.index("orphee.store") < order.index("orphee.analyze")
    assert order.index("orphee.analyze") < order.index("orphee.ui_mod")


def test_resolve_detects_cycle(tmp_path: Path) -> None:
    make_module(tmp_path, "a", provides='["cap.a"]', requires='["cap.b"]')
    make_module(tmp_path, "b", provides='["cap.b"]', requires='["cap.a"]')

    registry = Registry(Target.SERVER)
    registry.discover(tmp_path)
    with pytest.raises(KernelError, match="cycle"):
        registry.resolve()


def test_duplicate_provider_rejected(tmp_path: Path) -> None:
    make_module(tmp_path, "a", provides='["cap.x"]')
    make_module(tmp_path, "b", provides='["cap.x"]')

    registry = Registry(Target.SERVER)
    registry.discover(tmp_path)
    with pytest.raises(KernelError, match="capacité cap.x fournie par"):
        registry.resolve()


def test_external_requirements(tmp_path: Path) -> None:
    make_module(tmp_path, "analyze", requires='["storage.blob", "compute.torch"]')
    registry = Registry(Target.SERVER)
    registry.discover(tmp_path)
    assert registry.external_requirements() == {"storage.blob", "compute.torch"}
    assert [m.id for m in registry.resolve()] == ["orphee.analyze"]


def test_real_template_module_loads() -> None:
    """Le gabarit du dépôt est chargeable sur cible server (M0-4.4)."""
    registry = Registry(Target.SERVER)
    registry.discover(REPO_MODULES)
    module = registry.get("orphee.template")
    assert module.manifest.capabilities.provides == ["example.echo"]
