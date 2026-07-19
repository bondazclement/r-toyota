"""Importeurs SFZ / SF2 / dossier (critères M4-1.2 à M4-1.5)."""

from pathlib import Path

import numpy as np
import pytest
import soundfile
from orph_inst import Orphinst, compile_orphinst, decompile_orphinst
from orphee_instruments.importers.folder import import_folder
from orphee_instruments.importers.sfz import import_sfz, parse_sfz
from orphee_instruments.library import DEFAULT_SF2, bootstrap_fluid_gm
from orphee_instruments.taxonomy import gm_family, slugify

needs_fluid = pytest.mark.skipif(not DEFAULT_SF2.is_file(), reason="FluidR3_GM absent")

_SFZ = """
// Piano de test — deux couches de vélocité, round-robin sur la couche forte.
<control> default_path=samples/
<global> ampeg_attack=0.002 ampeg_release=0.35 ampeg_sustain=80
<group> lovel=0 hivel=63
<region> sample=c3 soft.wav lokey=c2 hikey=b3 pitch_keycenter=c3
loop_mode=loop_continuous loop_start=1000 loop_end=42000
<region> sample=c5-soft.wav key=c5 tune=-7 volume=-3.5
<group> lovel=64 hivel=127 seq_length=2
<region> sample=c4-hard.wav lokey=36 hikey=96 pitch_keycenter=60 seq_position=1
<region> sample=c4-hard-rr.wav lokey=36 hikey=96 pitch_keycenter=60 seq_position=2
<region> unknown_opcode=1 sample=c6-hard.wav key=84
"""


def test_sfz_parser_inheritance_and_paths() -> None:
    parsed = parse_sfz(_SFZ)
    assert len(parsed.regions) == 5
    # Héritage global→group→region.
    assert parsed.regions[0]["ampeg_attack"] == "0.002"
    assert parsed.regions[0]["lovel"] == "0"
    assert parsed.regions[2]["lovel"] == "64"
    # Chemin avec espace conservé, opcode inconnu compté mais ignoré.
    assert parsed.regions[0]["sample"] == "c3 soft.wav"
    assert parsed.default_path == "samples/"
    assert "unknown_opcode" in parsed.unknown_opcodes


def test_sfz_import_layers_and_zones(tmp_path: Path) -> None:
    sfz_path = tmp_path / "piano.sfz"
    sfz_path.write_text(_SFZ)
    model = import_sfz(
        sfz_path,
        instrument_id="test.piano.sfz-v1",
        name="Piano SFZ",
        family="keyboard.piano",
        license_name="CC0-1.0",
    )
    # 3 couches : (0,63,1), (64,127,1), (64,127,2 = round-robin).
    assert [(la.velocity_range, la.round_robin) for la in model.layers] == [
        ((0, 63), 1),
        ((64, 127), 1),
        ((64, 127), 2),
    ]
    soft = model.layers[0].zones[0]
    assert soft.sample == "samples/c3 soft.wav"
    assert soft.key_range == (36, 59) and soft.root_key == 48  # c2..b3, centre c3
    assert soft.loop.mode == "forward" and soft.loop.end == 42000
    c5 = model.layers[0].zones[1]
    assert c5.key_range == (72, 72) and c5.fine_tune_cents == -7 and c5.gain_centi_db == -350
    assert model.envelope.attack == 0.002 and model.envelope.release == 0.35
    # Round-trip binaire.
    assert decompile_orphinst(compile_orphinst(model)) == model


def test_folder_import_maps_detected_pitches(tmp_path: Path) -> None:
    rate = 22050
    time = np.arange(rate) / rate
    # Trois notes nettes + un fichier de bruit (non mappable).
    for midi, filename in ((48, "c3.wav"), (60, "c4.wav"), (72, "c5.wav")):
        freq = 440.0 * 2 ** ((midi - 69) / 12)
        tone = (0.6 * np.sin(2 * np.pi * freq * time) * np.exp(-time * 2)).astype(np.float32)
        soundfile.write(tmp_path / filename, tone, rate, subtype="FLOAT")
    rng = np.random.default_rng(7)
    soundfile.write(
        tmp_path / "noise.wav",
        rng.normal(0, 0.3, rate).astype(np.float32),
        rate,
        subtype="FLOAT",
    )

    result = import_folder(
        tmp_path,
        instrument_id="test.folder.tones-v1",
        name="Dossier de test",
        family="keyboard.piano",
        license_name="CC0-1.0",
    )
    zones = result.model.layers[0].zones
    assert [z.root_key for z in zones] == [48, 60, 72]
    # Couverture 0-127 sans trou ni recouvrement.
    assert zones[0].key_range[0] == 0 and zones[-1].key_range[1] == 127
    for previous, current in zip(zones, zones[1:], strict=False):
        assert current.key_range[0] == previous.key_range[1] + 1
    assert result.unpitched == ["noise.wav"]
    # Le paquet écrit est rechargeable.
    assert Orphinst.load(tmp_path) == result.model


@needs_fluid
def test_bootstrap_corpus_at_least_100_instruments() -> None:
    corpus = bootstrap_fluid_gm()
    assert len(corpus) >= 100  # critère M4-1.5
    assert len({item.instrument_id for item in corpus}) == len(corpus)
    assert all(item.license == "MIT" for item in corpus)
    families = {item.family for item in corpus}
    assert "keyboard.piano.grand" in families and "percussion.kit" in families


def test_taxonomy_and_slug() -> None:
    assert gm_family(0, 25) == "string.guitar.steel"
    assert gm_family(0, 24) == "string.guitar.nylon"
    assert gm_family(128, 0) == "percussion.kit"
    assert gm_family(0, 87) == "synth.lead"
    assert slugify("Yamaha Grand Piano") == "yamaha-grand-piano"
    assert slugify("  Éé!! ") == "instrument"
