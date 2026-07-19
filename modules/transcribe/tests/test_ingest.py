"""Tests d'ingestion M1 : décodage sandboxé, séparation de repli, pipeline+cache.

Les fixtures audio sont générées par ffmpeg (sinusoïdes) : hermétique et libre
de droits (M2 apportera le vrai corpus musical, PLAN WP2.0).
"""

import shutil
import subprocess
from pathlib import Path

import pytest
from orphee_common.blobstore import FsBlobStore
from orphee_transcribe.decode import UnsupportedMediaError, decode, probe
from orphee_transcribe.pipeline import ProgressEvent, run_ingest, separate_cache_key
from orphee_transcribe.separate import (
    STEM_KINDS,
    BandSplitSeparator,
    make_separator,
    presence,
)

pytestmark = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg absent")


@pytest.fixture(scope="module")
def tone_mp3(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """3 s de mélange 110+440+2500 Hz, stéréo, mp3."""
    path = tmp_path_factory.mktemp("audio") / "tone.mp3"
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=110:duration=3,volume=0.4",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:duration=3,volume=0.3",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=2500:duration=3,volume=0.2",
            "-filter_complex",
            "amix=inputs=3,aformat=channel_layouts=stereo",
            "-c:a",
            "libmp3lame",
            str(path),
        ],
        check=True,
    )
    return path


def test_probe_and_decode(tone_mp3: Path, tmp_path: Path) -> None:
    probed = probe(tone_mp3)
    assert probed.codec == "mp3"
    assert 2.5 < probed.duration_s < 3.6

    result = decode(tone_mp3, tmp_path)
    assert result.pcm_path.is_file()
    assert result.out_channels == 2
    assert not result.downmixed
    assert result.lufs_centi is not None and -4000 < result.lufs_centi < 0

    import soundfile

    info = soundfile.info(result.pcm_path)
    assert info.samplerate == 44_100
    assert info.subtype == "FLOAT"


def test_probe_rejects_garbage(tmp_path: Path) -> None:
    fake = tmp_path / "pas-audio.mp3"
    fake.write_text("ceci n'est pas de l'audio")
    with pytest.raises(UnsupportedMediaError):
        probe(fake)


def test_decode_rejects_too_long(tone_mp3: Path, tmp_path: Path) -> None:
    with pytest.raises(UnsupportedMediaError, match="durée"):
        decode(tone_mp3, tmp_path, max_duration_s=1.0)


def test_bandsplit_contract(tone_mp3: Path, tmp_path: Path) -> None:
    decoded = decode(tone_mp3, tmp_path)
    stems = BandSplitSeparator().separate(decoded.pcm_path, tmp_path)

    assert [s.kind for s in stems] == list(STEM_KINDS)
    # 110 Hz → bande "bass" nécessairement présente ; RMS relatifs cohérents.
    by_kind = {s.kind: s for s in stems}
    assert by_kind["bass"].present
    assert by_kind["bass"].rms_centi_dbfs > by_kind["other"].rms_centi_dbfs
    for stem in stems:
        assert stem.path.is_file()


def test_presence_threshold() -> None:
    assert presence(1.0, 1.0) == (True, 0)
    present, relative = presence(1.0, 0.001)  # −60 dB → absent
    assert not present and relative == -6000
    assert presence(1.0, 0.0)[0] is False
    assert presence(0.0, 1.0)[0] is False


def test_pipeline_with_cache(tone_mp3: Path, tmp_path: Path) -> None:
    blobs = FsBlobStore(tmp_path / "blobs")
    source_hash = blobs.put_file(tone_mp3)
    events: list[ProgressEvent] = []
    separator = make_separator("bandsplit")

    result = run_ingest(tone_mp3, source_hash, blobs, separator, events.append)
    assert len(result.stems) == 6
    assert not result.separate_cached
    for stem in result.stems:
        assert blobs.exists(stem.blob_hash)
    steps = [(e.step, e.state) for e in events]
    assert steps[0] == ("decode", "running")
    assert steps[-1] == ("separate", "succeeded")

    # Relance avec cache : la séparation n'est pas refaite (SPEC §4.9).
    cache = {separate_cache_key(result.pcm_hash, separator.name, separator.version): result.stems}
    events.clear()
    rerun = run_ingest(
        tone_mp3, source_hash, blobs, separator, events.append, stem_cache_get=cache.get
    )
    assert rerun.separate_cached
    assert rerun.stems == result.stems
    assert any(e.step == "separate" and e.cached for e in events)


def test_pipeline_failure_reports_step(tmp_path: Path) -> None:
    blobs = FsBlobStore(tmp_path / "blobs")
    bad = tmp_path / "bad.wav"
    bad.write_bytes(b"RIFFxxxx")
    events: list[ProgressEvent] = []
    with pytest.raises(UnsupportedMediaError):
        run_ingest(bad, "0" * 64, blobs, make_separator("bandsplit"), events.append)
    assert events[-1].step == "decode" and events[-1].state == "failed"
