"""E2E API M4 : corpus → indexation pgvector → recherche, previews, imports.

Critères couverts : k-NN < 100 ms (M4-2.4), appariements plausibles
piano→pianos / guitare acier→guitares (M4-3.1), 6 endpoints SPEC §7.4
(M4-3.3). Nécessite PostgreSQL (pgvector) + fluidsynth + FluidR3_GM.
"""

import asyncio
import io
import os
import shutil
import subprocess
import time
import zipfile
from collections.abc import Iterator
from pathlib import Path

import httpx
import numpy as np
import pytest
import soundfile
from alembic import command
from alembic.config import Config
from orphee_common.soundfont import find_soundfont

API_DIR = Path(__file__).resolve().parents[1]
TEST_DB_URL = os.environ.get(
    "ORPHEE_TEST_DATABASE_URL",
    "postgresql+asyncpg://orphee:orphee@localhost:5433/orphee_test",
)
SOUNDFONT = find_soundfont() or Path("/usr/share/soundfonts/FluidR3_GM.sf2")

pytestmark = pytest.mark.skipif(
    shutil.which("fluidsynth") is None or shutil.which("ffmpeg") is None or not SOUNDFONT.is_file(),
    reason="fluidsynth/ffmpeg/FluidR3_GM absents",
)

# Sous-ensemble contrasté du corpus (l'amorçage complet est un job serveur).
SUBSET = [(0, 0), (0, 2), (0, 24), (0, 25), (0, 33), (0, 73)]


def _db_reachable() -> bool:
    import socket

    host = TEST_DB_URL.split("@")[1].split("/")[0]
    name, _, port = host.partition(":")
    try:
        with socket.create_connection((name, int(port or 5432)), timeout=2):
            return True
    except OSError:
        return False


@pytest.fixture
def instruments_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    if not _db_reachable():
        pytest.skip("PostgreSQL de test injoignable")
    monkeypatch.setenv("ORPHEE_ENV", "test")
    monkeypatch.setenv("ORPHEE_SECRET_KEY", "secret-de-test-instruments-suffisamment-long")
    monkeypatch.setenv("ORPHEE_BOOTSTRAP_USER_EMAIL", "clement@example.org")
    monkeypatch.setenv("ORPHEE_BOOTSTRAP_USER_PASSWORD", "correct-horse")
    monkeypatch.setenv("ORPHEE_COOKIE_SECURE", "false")
    monkeypatch.setenv("ORPHEE_LOG_JSON", "false")
    monkeypatch.setenv("ORPHEE_DATABASE_URL", TEST_DB_URL)
    monkeypatch.setenv("ORPHEE_BLOB_ROOT", str(tmp_path / "blobs"))
    monkeypatch.setenv("ORPHEE_QUEUE", "sync")
    from app.config import get_settings

    get_settings.cache_clear()
    command.upgrade(Config(str(API_DIR / "alembic.ini")), "head")
    _truncate()
    yield
    get_settings.cache_clear()


def _truncate() -> None:
    async def run() -> None:
        from sqlalchemy import text
        from sqlalchemy.ext.asyncio import create_async_engine

        engine = create_async_engine(TEST_DB_URL)
        async with engine.begin() as connection:
            await connection.execute(
                text(
                    "TRUNCATE users, projects, tracks, instruments, instrument_renders,"
                    " fingerprints, corpus_stats CASCADE"
                )
            )
        await engine.dispose()

    asyncio.run(run())


async def _index_subset() -> float:
    """Corpus restreint indexé ; renvoie la durée du k-NN brut (secondes)."""
    from app import models
    from app.instrument_index import index_instrument, refresh_corpus_stats, sync_corpus
    from sqlalchemy import select
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

    engine = create_async_engine(TEST_DB_URL)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    try:
        await sync_corpus(sessions, SOUNDFONT)
        async with sessions() as session:
            rows = (
                await session.scalars(
                    select(models.Instrument).where(
                        models.Instrument.source_bank.in_({b for b, _ in SUBSET}),
                    )
                )
            ).all()
            targets = [row for row in rows if (row.source_bank, row.source_program) in SUBSET]
        assert len(targets) == len(SUBSET), "presets du sous-ensemble introuvables"
        for row in targets:
            points = await index_instrument(sessions, row.id)
            assert points == 24, f"{row.instrument_id} : {points} empreintes"
        await refresh_corpus_stats(sessions)

        # Critère M4-2.4 : k-NN cosinus sur centroïdes < 100 ms.
        probe = [0.0] * models.EMBEDDING_DIM
        async with sessions() as session:
            start = time.perf_counter()
            await session.scalars(
                select(models.Instrument.instrument_id)
                .where(models.Instrument.embedding_centroid.is_not(None))
                .order_by(models.Instrument.embedding_centroid.cosine_distance(probe))
                .limit(10)
            )
            return time.perf_counter() - start
    finally:
        await engine.dispose()


def _render_clip(program: int, pitches: list[int], out: Path) -> Path:
    """Petit extrait mélodique via FluidSynth (vérité terrain du timbre)."""
    import pretty_midi

    pm = pretty_midi.PrettyMIDI(initial_tempo=90.0)
    instrument = pretty_midi.Instrument(program=program)
    for index, pitch in enumerate(pitches):
        instrument.notes.append(
            pretty_midi.Note(velocity=95, pitch=pitch, start=index * 0.6, end=index * 0.6 + 0.55)
        )
    pm.instruments.append(instrument)
    midi_path = out.with_suffix(".mid")
    pm.write(str(midi_path))
    subprocess.run(
        [
            "fluidsynth",
            "-ni",
            "-R",
            "0",
            "-C",
            "0",
            "-F",
            str(out),
            "-r",
            "22050",
            str(SOUNDFONT),
            str(midi_path),
        ],
        check=True,
        capture_output=True,
    )
    return out


async def _client_for_app() -> tuple[httpx.AsyncClient, object]:
    from app.config import get_settings
    from app.main import create_app

    app = create_app(get_settings())
    transport = httpx.ASGITransport(app=app)
    client = httpx.AsyncClient(transport=transport, base_url="http://testserver")
    return client, app


async def test_instruments_library_and_matching(instruments_env: None, tmp_path: Path) -> None:
    knn_seconds = await _index_subset()
    assert knn_seconds < 0.1, f"k-NN {knn_seconds * 1000:.1f} ms ≥ 100 ms"

    client, app = await _client_for_app()
    async with app.router.lifespan_context(app), client:  # type: ignore[attr-defined]
        login = await client.post(
            "/api/v1/auth/login",
            json={"email": "clement@example.org", "password": "correct-horse"},
        )
        assert login.status_code == 200

        # Liste + filtres (famille par préfixe, q, licence). Le corpus
        # complet (M4-1.5 : ≥ 100) est enregistré, le sous-ensemble indexé.
        everything = (await client.get("/api/v1/instruments", params={"limit": 500})).json()
        assert len(everything) >= 100
        assert sum(1 for item in everything if item["indexed"]) == len(SUBSET)
        guitars = (
            await client.get("/api/v1/instruments", params={"family": "string.guitar"})
        ).json()
        assert guitars and all(g["family"].startswith("string.guitar") for g in guitars)
        assert {"string.guitar.nylon", "string.guitar.steel"} <= {g["family"] for g in guitars}
        assert (await client.get("/api/v1/instruments", params={"license": "MIT"})).json() != []
        named = (await client.get("/api/v1/instruments", params={"q": "flute"})).json()
        assert any(item["family"] == "pipe.flute" for item in named)
        flute = next(item for item in named if item["family"] == "pipe.flute")

        # Détail + preview mp3.
        detail = (await client.get(f"/api/v1/instruments/{flute['id']}")).json()
        assert detail["render_count"] == 24 and detail["source_kind"] == "sf2"
        preview = await client.get(flute["preview_url"])
        assert preview.status_code == 200
        assert preview.headers["content-type"] == "audio/mpeg"
        assert len(preview.content) > 4000

        # M4-3.1 : piano → pianos, guitare acier → guitares (avec explication).
        piano_clip = _render_clip(0, [60, 64, 67, 72], tmp_path / "piano.wav")
        with open(piano_clip, "rb") as handle:
            matches = (
                await client.post(
                    "/api/v1/instruments/search-by-audio",
                    files={"file": ("piano.wav", handle, "audio/wav")},
                )
            ).json()
        assert matches[0]["family"].startswith("keyboard.piano"), matches[0]
        assert len(matches[0]["explanation"]) == 5
        assert matches[0]["score"] > matches[-1]["score"]

        steel_clip = _render_clip(25, [52, 57, 61, 64], tmp_path / "steel.wav")
        with open(steel_clip, "rb") as handle:
            matches = (
                await client.post(
                    "/api/v1/instruments/search-by-audio",
                    files={"file": ("steel.wav", handle, "audio/wav")},
                )
            ).json()
        top_families = [m["family"] for m in matches[:3]]
        assert any(f.startswith("string.guitar") for f in top_families), top_families

        # Import .zip d'échantillons bruts → enregistré, réindexable.
        rate = 22050
        t = np.arange(rate) / rate
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            for midi, filename in ((57, "a3.wav"), (69, "a4.wav")):
                freq = 440.0 * 2 ** ((midi - 69) / 12)
                tone = (0.6 * np.sin(2 * np.pi * freq * t) * np.exp(-t * 3)).astype(np.float32)
                wav = io.BytesIO()
                soundfile.write(wav, tone, rate, format="WAV", subtype="FLOAT")
                archive.writestr(filename, wav.getvalue())
        imported = await client.post(
            "/api/v1/instruments/import",
            params={"license": "CC0-1.0", "family": "keyboard.piano", "name": "Maison"},
            files={"file": ("maison.zip", buffer.getvalue(), "application/zip")},
        )
        assert imported.status_code == 201, imported.text
        body = imported.json()
        assert len(body["imported"]) == 1
        new_id = body["imported"][0]["id"]
        assert not body["imported"][0]["indexed"]

        # Licence obligatoire (SPEC §12).
        refused = await client.post(
            "/api/v1/instruments/import",
            files={"file": ("x.zip", b"PK", "application/zip")},
        )
        assert refused.status_code == 422

        reindexed = await client.post(f"/api/v1/instruments/{new_id}/reindex")
        assert reindexed.status_code == 200
        assert reindexed.json()["fingerprints"] == 24
        detail = (await client.get(f"/api/v1/instruments/{new_id}")).json()
        assert detail["indexed"] is True


async def test_m4_exit_track_matches(instruments_env: None, tmp_path: Path) -> None:
    """Test de sortie M4 (PLAN M4-3.5) : mp3 piano+guitare+batterie →
    stems + partition + grille d'accords + top-N justifié par piste."""
    import pretty_midi

    await _index_subset()

    # Morceau à trois instruments (piano, guitare acier, batterie GM).
    pm = pretty_midi.PrettyMIDI(initial_tempo=110.0)
    piano = pretty_midi.Instrument(program=0)
    guitar = pretty_midi.Instrument(program=25)
    drums = pretty_midi.Instrument(program=0, is_drum=True)
    for bar in range(4):
        start = bar * 2.0
        for offset, pitch in ((0.0, 60), (0.5, 64), (1.0, 67), (1.5, 72)):
            piano.notes.append(
                pretty_midi.Note(
                    velocity=90, pitch=pitch, start=start + offset, end=start + offset + 0.45
                )
            )
        for offset, pitch in ((0.0, 40), (1.0, 45)):
            guitar.notes.append(
                pretty_midi.Note(
                    velocity=85, pitch=pitch, start=start + offset, end=start + offset + 0.9
                )
            )
        for offset, pitch in ((0.0, 36), (0.5, 42), (1.0, 38), (1.5, 42)):
            drums.notes.append(
                pretty_midi.Note(
                    velocity=100, pitch=pitch, start=start + offset, end=start + offset + 0.2
                )
            )
    pm.instruments.extend([piano, guitar, drums])
    midi_path = tmp_path / "trio.mid"
    wav_path = tmp_path / "trio.wav"
    mp3_path = tmp_path / "trio.mp3"
    pm.write(str(midi_path))
    subprocess.run(
        ["fluidsynth", "-ni", "-F", str(wav_path), "-r", "44100", str(SOUNDFONT), str(midi_path)],
        check=True,
        capture_output=True,
    )
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-i", str(wav_path), "-c:a", "libmp3lame", str(mp3_path)],
        check=True,
    )

    client, app = await _client_for_app()
    async with app.router.lifespan_context(app), client:  # type: ignore[attr-defined]
        login = await client.post(
            "/api/v1/auth/login",
            json={"email": "clement@example.org", "password": "correct-horse"},
        )
        assert login.status_code == 200
        project = await client.post("/api/v1/projects", json={"name": "Sortie M4"})
        project_id = project.json()["id"]
        upload = await client.post(
            f"/api/v1/projects/{project_id}/tracks",
            files={"file": ("trio.mp3", mp3_path.read_bytes(), "audio/mpeg")},
        )
        track_id = upload.json()["id"]
        job_id = (await client.post(f"/api/v1/tracks/{track_id}/analyze")).json()["job_id"]
        for _ in range(300):
            job = (await client.get(f"/api/v1/jobs/{job_id}")).json()
            if job["state"] in ("succeeded", "failed"):
                break
            await asyncio.sleep(0.2)
        assert job["state"] == "succeeded", job

        # Module 1 complet : stems + partition + grille + appariements.
        detail = (await client.get(f"/api/v1/tracks/{track_id}")).json()
        assert detail["score"]["note_count"] > 0
        grid = (await client.get(f"/api/v1/tracks/{track_id}/chords")).json()
        assert grid["chords"], "grille d'accords absente"

        per_stem = (await client.get(f"/api/v1/tracks/{track_id}/matches")).json()
        assert per_stem, "aucun stem apparié"
        indexed = sum(
            1
            for item in (await client.get("/api/v1/instruments", params={"limit": 500})).json()
            if item["indexed"]
        )
        for entry in per_stem:
            top = entry["matches"]
            assert len(top) == min(10, indexed), (entry["stem"], len(top))
            scores = [m["score"] for m in top]
            assert scores == sorted(scores, reverse=True)
            assert all(m["explanation"] for m in top), "justification manquante"
            assert all(m["preview_url"] for m in top)
            assert all(m["license"] for m in top)  # licence stockée (SPEC §12)
