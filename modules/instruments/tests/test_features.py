"""Descripteurs sur signaux synthétiques (M4-2.2) + embeddings + rendu."""

from typing import Any

import numpy as np
import pytest
from orphee_instruments.descriptors import (
    DESCRIPTOR_DIM,
    DESCRIPTOR_NAMES,
    compute_descriptors,
)
from orphee_instruments.embedding import EMBEDDING_DIM, MelProjectionEmbedding
from orphee_instruments.library import DEFAULT_SF2, SourceRef
from orphee_instruments.render import (
    DYNAMICS,
    PITCH_GRID,
    FluidSynthRenderer,
    grid_points,
)

SR = 22050


def _index(name: str) -> int:
    return DESCRIPTOR_NAMES.index(name)


def _sine(freq: float = 440.0, seconds: float = 1.5) -> np.ndarray[Any, Any]:
    t = np.arange(int(seconds * SR)) / SR
    return np.asarray(0.7 * np.sin(2 * np.pi * freq * t), dtype=np.float32)


def _sawtooth(freq: float = 220.0, seconds: float = 1.5) -> np.ndarray[Any, Any]:
    t = np.arange(int(seconds * SR)) / SR
    return np.asarray(0.7 * (2.0 * ((t * freq) % 1.0) - 1.0), dtype=np.float32)


def _square(freq: float = 220.0, seconds: float = 1.5) -> np.ndarray[Any, Any]:
    t = np.arange(int(seconds * SR)) / SR
    return np.asarray(0.7 * np.sign(np.sin(2 * np.pi * freq * t)), dtype=np.float32)


def _noise(seconds: float = 1.5) -> np.ndarray[Any, Any]:
    rng = np.random.default_rng(11)
    return np.asarray(rng.normal(0, 0.3, int(seconds * SR)), dtype=np.float32)


def test_descriptor_dimension_and_names() -> None:
    assert DESCRIPTOR_DIM == len(DESCRIPTOR_NAMES) >= 100  # « ~120 d »
    assert len(set(DESCRIPTOR_NAMES)) == DESCRIPTOR_DIM
    vector = compute_descriptors(_sine(), SR)
    assert vector.shape == (DESCRIPTOR_DIM,) and vector.dtype == np.float32
    assert np.isfinite(vector).all()


def test_reference_values_on_synthetic_signals() -> None:
    sine = compute_descriptors(_sine(), SR)
    saw = compute_descriptors(_sawtooth(), SR)
    square = compute_descriptors(_square(), SR)
    noise = compute_descriptors(_noise(), SR)

    flatness = _index("spectral_flatness_mean")
    assert noise[flatness] > 10 * max(sine[flatness], 1e-6)  # bruit ⇒ spectre plat
    hnr = _index("hnr")
    assert sine[hnr] > 20.0 > noise[hnr]  # sinus quasi pur vs bruit
    # Sinus : un seul partiel ⇒ tristimulus1 ≈ 1 ; dent de scie : partiels riches.
    t1 = _index("tristimulus1")
    assert sine[t1] > 0.9 > saw[t1]
    # Carré : partiels impairs dominants ⇒ ratio impairs/pairs >> dent de scie.
    odd_even = _index("odd_even_ratio")
    assert square[odd_even] > saw[odd_even] + 0.5
    # Centroïde : la dent de scie est plus brillante que le sinus grave.
    centroid = _index("spectral_centroid_mean")
    assert saw[centroid] > sine[centroid]
    # Inharmonicité quasi nulle sur signaux exactement harmoniques.
    inharm = _index("inharmonicity")
    assert sine[inharm] < 0.02 and saw[inharm] < 0.02


def test_attack_and_decay() -> None:
    t = np.arange(int(1.5 * SR)) / SR
    tone = np.sin(2 * np.pi * 440 * t).astype(np.float32)
    pluck = (tone * np.exp(-t * 8)).astype(np.float32)  # attaque nette, extinction rapide
    pad_env = np.clip(t / 0.8, 0, 1).astype(np.float32)  # attaque de 0,8 s
    pad = (tone * pad_env).astype(np.float32)

    pluck_d = compute_descriptors(pluck, SR)
    pad_d = compute_descriptors(pad, SR)
    attack = _index("attack_time")
    assert pluck_d[attack] < 0.1 < pad_d[attack]
    decay = _index("decay_slope")
    assert pluck_d[decay] > pad_d[decay]
    centroid_t = _index("temporal_centroid")
    assert pluck_d[centroid_t] < pad_d[centroid_t]


def test_silence_yields_zero_vector() -> None:
    assert not compute_descriptors(np.zeros(SR, np.float32), SR).any()


def test_embedding_deterministic_and_discriminative() -> None:
    model = MelProjectionEmbedding()
    a1 = model.embed(_sine(), SR)
    a2 = model.embed(_sine(), SR)
    b = model.embed(_noise(), SR)
    assert a1.shape == (EMBEDDING_DIM,)
    assert np.allclose(a1, a2)  # déterministe
    assert abs(float(np.linalg.norm(a1)) - 1.0) < 1e-4  # L2-normalisé
    assert float(a1 @ b) < 0.7  # signaux différents ⇒ cosinus nettement < 1
    assert float(a1 @ model.embed(_sine(441.0), SR)) > 0.9  # quasi identiques


def test_sampler_renderer_transposes(tmp_path) -> None:  # type: ignore[no-untyped-def]
    import soundfile
    from orph_inst import InstrumentMeta, Layer, Orphinst, Zone
    from orphee_instruments.render import RENDER_SR, SamplerRenderer

    # Paquet minimal : un la3 (A4=69 → 440 Hz) échantillonné.
    (tmp_path / "samples").mkdir()
    soundfile.write(tmp_path / "samples/a4.wav", _sine(440.0, 2.5), SR, subtype="FLOAT")
    model = Orphinst(
        instrument=InstrumentMeta(
            id="test.sampler.a4-v1", name="A4", family="synth.lead", license="CC0-1.0"
        ),
        layers=[Layer(zones=[Zone(key_range=(0, 127), root_key=69, sample="samples/a4.wav")])],
    )
    (tmp_path / "instrument.orphinst.toml").write_bytes(model.to_toml_bytes())

    renderer = SamplerRenderer()
    source = SourceRef(kind="orphinst", path=str(tmp_path))
    up = renderer.render_note(source, 81, 100)  # +1 octave → 880 Hz
    spectrum = np.abs(np.fft.rfft(up.audio[:RENDER_SR]))
    peak_hz = float(np.fft.rfftfreq(RENDER_SR, 1 / RENDER_SR)[int(spectrum.argmax())])
    assert abs(peak_hz - 880.0) < 6.0
    # Vélocité : pp moins fort que ff.
    pp = renderer.render_note(source, 69, 32).audio
    ff = renderer.render_note(source, 69, 112).audio
    assert float(np.abs(ff).max()) > float(np.abs(pp).max()) > 0


needs_fluid = pytest.mark.skipif(not DEFAULT_SF2.is_file(), reason="FluidR3_GM absent")


@needs_fluid
def test_fluidsynth_grid_render() -> None:
    source = SourceRef(kind="sf2", path=str(DEFAULT_SF2), bank=0, program=0)
    notes = FluidSynthRenderer().render_grid(source)
    assert len(notes) == len(PITCH_GRID) * len(DYNAMICS) == len(grid_points())
    by_key = {(n.pitch, n.dynamic): n for n in notes}
    # Chaque tranche est non vide et ff > pp en énergie.
    for pitch in PITCH_GRID:
        pp = float(np.sqrt(np.mean(by_key[(pitch, "pp")].audio ** 2)))
        ff = float(np.sqrt(np.mean(by_key[(pitch, "ff")].audio ** 2)))
        assert ff > pp > 1e-5
