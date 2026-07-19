"""Tests du modèle de manifeste module.toml (SPEC §2.1)."""

from pathlib import Path

import pytest
from orphee_kernel.manifest import ManifestError, load_manifest
from orphee_kernel.targets import Target

VALID = """
[module]
id = "orphee.transcribe"
version = "0.1.0"
runtime = "python"
targets = ["server", "desktop"]
description = "Transcription automatique multi-pistes"

[capabilities]
provides = ["analysis.transcribe"]
requires = ["storage.blob", "compute.torch"]

[io]
inputs = [{ name = "audio", type = "AudioAsset" }]
outputs = [{ name = "score", type = "Score" }]

[resources]
gpu_optional = true
peak_ram_mb = 6000
"""


def write(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "module.toml"
    path.write_text(text, encoding="utf-8")
    return path


def test_valid_manifest(tmp_path: Path) -> None:
    manifest = load_manifest(write(tmp_path, VALID))
    assert manifest.id == "orphee.transcribe"
    assert manifest.module.runtime == "python"
    assert manifest.supports(Target.SERVER)
    assert not manifest.supports(Target.MCU)
    assert manifest.capabilities.provides == ["analysis.transcribe"]
    assert manifest.io.inputs[0].type == "AudioAsset"
    assert manifest.resources.peak_ram_mb == 6000


def test_missing_file(tmp_path: Path) -> None:
    with pytest.raises(ManifestError, match="introuvable"):
        load_manifest(tmp_path / "absent.toml")


def test_invalid_toml(tmp_path: Path) -> None:
    with pytest.raises(ManifestError, match="TOML invalide"):
        load_manifest(write(tmp_path, "[module\nid="))


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("id", '"PasValide"'),
        ("id", '"orphee"'),  # au moins deux segments
        ("version", '"1.0"'),  # pas SemVer
        ("runtime", '"rust"'),
        ("targets", "[]"),  # au moins une cible
        ("targets", '["gameboy"]'),
    ],
)
def test_invalid_fields(tmp_path: Path, field: str, value: str) -> None:
    text = VALID.replace(
        {
            "id": 'id = "orphee.transcribe"',
            "version": 'version = "0.1.0"',
            "runtime": 'runtime = "python"',
            "targets": 'targets = ["server", "desktop"]',
        }[field],
        f"{field} = {value}",
    )
    with pytest.raises(ManifestError, match="manifeste invalide"):
        load_manifest(write(tmp_path, text))


def test_unknown_key_rejected(tmp_path: Path) -> None:
    with pytest.raises(ManifestError, match="manifeste invalide"):
        load_manifest(write(tmp_path, VALID + "\n[module.extra]\nx = 1\n"))


def test_invalid_capability(tmp_path: Path) -> None:
    text = VALID.replace('provides = ["analysis.transcribe"]', 'provides = ["Analysis"]')
    with pytest.raises(ManifestError, match="manifeste invalide"):
        load_manifest(write(tmp_path, text))
