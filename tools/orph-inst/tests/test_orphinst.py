"""Round-trip TOML ↔ binaire + profil mcu (critères M4-1.1)."""

from pathlib import Path

import numpy as np
import pytest
import soundfile
from orph_inst import (
    Envelope,
    InstrumentMeta,
    Layer,
    Loop,
    Orphinst,
    Profile,
    Zone,
    apply_profile,
    compile_orphinst,
    decompile_orphinst,
)
from orph_inst.cli import main
from pydantic import ValidationError


def _model() -> Orphinst:
    return Orphinst(
        instrument=InstrumentMeta(
            id="orphee.piano.test-v1",
            name="Piano de test",
            family="keyboard.piano.grand",
            license="CC0-1.0",
        ),
        layers=[
            Layer(
                velocity_range=(0, 63),
                zones=[
                    Zone(
                        key_range=(21, 60),
                        root_key=48,
                        sample="samples/c3-soft.wav",
                        loop=Loop(start=1000, end=42000, mode="forward"),
                        fine_tune_cents=-4,
                        gain_centi_db=-150,
                    )
                ],
            ),
            Layer(
                velocity_range=(64, 127),
                zones=[Zone(key_range=(21, 108), root_key=60, sample="samples/c4-hard.wav")],
            ),
            Layer(
                velocity_range=(64, 127),
                round_robin=2,
                zones=[Zone(key_range=(21, 108), root_key=60, sample="samples/c4-hard.wav")],
            ),
        ],
        envelope=Envelope(attack=0.002, decay=0.5, sustain=0.8, release=0.4),
        profiles={
            "mcu": Profile(
                max_layers=2, sample_rate=22050, sample_format="pcm_s16", round_robin=False
            )
        },
    )


def test_roundtrip_model_binary_toml() -> None:
    model = _model()
    raw = compile_orphinst(model)
    assert raw[4:8] == b"OINS"
    back = decompile_orphinst(raw)
    assert back == model
    # Round-trip TOML également (la quantification ms/Q15 est déjà appliquée).
    assert Orphinst.from_toml_bytes(model.to_toml_bytes()) == model
    # Et le binaire est stable octet à octet.
    assert compile_orphinst(back) == raw


def test_validation_rejects_bad_packages() -> None:
    with pytest.raises(ValidationError, match="key_range"):
        Zone(key_range=(60, 40), root_key=50, sample="samples/x.wav")
    with pytest.raises(ValidationError, match="relatif"):
        Zone(key_range=(0, 127), root_key=60, sample="../evil.wav")
    with pytest.raises(ValidationError, match="end <= start"):
        Loop(start=100, end=50, mode="forward")
    with pytest.raises(ValidationError, match="id invalide"):
        InstrumentMeta(id="Pas Un Id", name="x", family="f", license="MIT")


def _write_package(package: Path, seconds: float = 0.5, rate: int = 44100) -> Orphinst:
    model = _model()
    (package / "samples").mkdir(parents=True)
    time = np.arange(int(seconds * rate)) / rate
    for zone_sample, freq in (("samples/c3-soft.wav", 130.8), ("samples/c4-hard.wav", 261.6)):
        tone = (0.5 * np.sin(2 * np.pi * freq * time)).astype(np.float32)
        soundfile.write(package / zone_sample, tone, rate, subtype="FLOAT")
    (package / "instrument.orphinst.toml").write_bytes(model.to_toml_bytes())
    return model


def test_mcu_profile_degrades(tmp_path: Path) -> None:
    package = tmp_path / "pkg"
    model = _write_package(package)
    out = tmp_path / "pkg-mcu"

    degraded = apply_profile(model, package, out, "mcu")

    assert degraded.instrument.id == "orphee.piano.test-v1.mcu"
    # round_robin replié + max_layers=2 → 2 couches couvrant 0-127 sans trou.
    assert len(degraded.layers) == 2
    assert degraded.layers[0].velocity_range[0] == 0
    assert degraded.layers[-1].velocity_range[1] == 127
    assert degraded.layers[0].velocity_range[1] + 1 == degraded.layers[1].velocity_range[0]
    assert all(layer.round_robin == 1 for layer in degraded.layers)

    info = soundfile.info(str(out / "samples/c3-soft.wav"))
    assert info.samplerate == 22050
    assert info.subtype == "PCM_16"
    # Boucle recalée au ratio 22050/44100.
    zone = degraded.layers[0].zones[0]
    assert (zone.loop.start, zone.loop.end) == (500, 21000)
    # Le paquet dégradé est rechargeable et compilable.
    reloaded = Orphinst.load(out)
    assert decompile_orphinst(compile_orphinst(reloaded)) == reloaded


def test_cli_validate_build_decompile(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    package = tmp_path / "pkg"
    _write_package(package)

    assert main(["validate", str(package)]) == 0
    assert "orphee.piano.test-v1 : OK" in capsys.readouterr().out

    binary = tmp_path / "inst.orphinst"
    assert main(["build", str(package), "-o", str(binary)]) == 0
    assert binary.read_bytes()[4:8] == b"OINS"

    toml_out = tmp_path / "back.toml"
    assert main(["decompile", str(binary), "-o", str(toml_out)]) == 0
    assert Orphinst.from_toml_bytes(toml_out.read_bytes()) == Orphinst.load(package)

    mcu_binary = tmp_path / "inst-mcu.orphinst"
    assert (
        main(
            [
                "build",
                str(package),
                "-o",
                str(mcu_binary),
                "--profile",
                "mcu",
                "--out-dir",
                str(tmp_path / "pkg-mcu"),
            ]
        )
        == 0
    )
    assert decompile_orphinst(mcu_binary.read_bytes()).instrument.id.endswith(".mcu")

    # Échantillon manquant → validate échoue.
    (package / "samples/c3-soft.wav").unlink()
    assert main(["validate", str(package)]) == 1
