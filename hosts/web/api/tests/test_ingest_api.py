"""E2E API M1 : login → projet → upload mp3 → analyse → stems servis signés.

Nécessite un PostgreSQL de test (ORPHEE_TEST_DATABASE_URL, défaut
localhost:5433/orphee_test — voir CI `services:`) et ffmpeg ; sinon skip.
"""

import asyncio
import io
import os
import shutil
import subprocess
from collections.abc import Iterator
from pathlib import Path

import httpx
import pytest
from alembic import command
from alembic.config import Config

API_DIR = Path(__file__).resolve().parents[1]
TEST_DB_URL = os.environ.get(
    "ORPHEE_TEST_DATABASE_URL",
    "postgresql+asyncpg://orphee:orphee@localhost:5433/orphee_test",
)

pytestmark = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg absent")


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
def ingest_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    if not _db_reachable():
        pytest.skip("PostgreSQL de test injoignable")
    monkeypatch.setenv("ORPHEE_ENV", "test")
    monkeypatch.setenv("ORPHEE_SECRET_KEY", "secret-de-test-ingestion-suffisamment-long")
    monkeypatch.setenv("ORPHEE_BOOTSTRAP_USER_EMAIL", "clement@example.org")
    monkeypatch.setenv("ORPHEE_BOOTSTRAP_USER_PASSWORD", "correct-horse")
    monkeypatch.setenv("ORPHEE_COOKIE_SECURE", "false")
    monkeypatch.setenv("ORPHEE_LOG_JSON", "false")
    monkeypatch.setenv("ORPHEE_DATABASE_URL", TEST_DB_URL)
    monkeypatch.setenv("ORPHEE_BLOB_ROOT", str(tmp_path / "blobs"))
    monkeypatch.setenv("ORPHEE_QUEUE", "sync")
    monkeypatch.setenv("ORPHEE_SEPARATOR", "bandsplit")
    from app.config import get_settings

    get_settings.cache_clear()
    command.upgrade(Config(str(API_DIR / "alembic.ini")), "head")
    _truncate_all()
    yield
    get_settings.cache_clear()


def _truncate_all() -> None:
    """Base de test propre entre les exécutions (les runs partagent le Postgres)."""

    async def run() -> None:
        from sqlalchemy import text
        from sqlalchemy.ext.asyncio import create_async_engine

        engine = create_async_engine(TEST_DB_URL)
        async with engine.begin() as connection:
            await connection.execute(
                text(
                    "TRUNCATE users, projects, tracks, audio_assets, stems, jobs, job_steps CASCADE"
                )
            )
        await engine.dispose()

    asyncio.run(run())


@pytest.fixture
def tone_mp3_bytes(tmp_path: Path) -> bytes:
    path = tmp_path / "morceau.mp3"
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=110:duration=2,volume=0.4",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=880:duration=2,volume=0.3",
            "-filter_complex",
            "amix=inputs=2,aformat=channel_layouts=stereo",
            "-c:a",
            "libmp3lame",
            str(path),
        ],
        check=True,
    )
    return path.read_bytes()


async def _client(app) -> httpx.AsyncClient:  # type: ignore[no-untyped-def]
    transport = httpx.ASGITransport(app=app)
    return httpx.AsyncClient(transport=transport, base_url="http://test")


async def test_full_ingestion_flow(ingest_env: None, tone_mp3_bytes: bytes) -> None:
    from app.main import create_app

    app = create_app()
    async with app.router.lifespan_context(app):
        client = await _client(app)
        async with client:
            login = await client.post(
                "/api/v1/auth/login",
                json={"email": "clement@example.org", "password": "correct-horse"},
            )
            assert login.status_code == 200

            project = await client.post(
                "/api/v1/projects", json={"name": "Répétition du 19 juillet"}
            )
            assert project.status_code == 201
            project_id = project.json()["id"]

            # Extension refusée avant tout stockage.
            refused = await client.post(
                f"/api/v1/projects/{project_id}/tracks",
                files={"file": ("script.exe", b"MZ", "application/octet-stream")},
            )
            assert refused.status_code == 415

            upload = await client.post(
                f"/api/v1/projects/{project_id}/tracks",
                files={"file": ("morceau.mp3", io.BytesIO(tone_mp3_bytes), "audio/mpeg")},
            )
            assert upload.status_code == 201, upload.text
            track_id = upload.json()["id"]
            assert upload.json()["status"] == "uploaded"

            analyze = await client.post(f"/api/v1/tracks/{track_id}/analyze")
            assert analyze.status_code == 202
            job_id = analyze.json()["job_id"]

            # La file sync tourne dans un thread : on sonde jusqu'à l'état final.
            for _ in range(200):
                job = (await client.get(f"/api/v1/jobs/{job_id}")).json()
                if job["state"] in ("succeeded", "failed"):
                    break
                await asyncio.sleep(0.1)
            assert job["state"] == "succeeded", job

            steps = {s["name"]: s for s in job["steps"]}
            assert steps["decode"]["state"] == "succeeded"
            assert steps["separate"]["progress_permille"] == 1000

            stems = (await client.get(f"/api/v1/tracks/{track_id}/stems")).json()
            assert [s["kind"] for s in stems] == [
                "drums",
                "bass",
                "vocals",
                "guitar",
                "piano",
                "other",
            ]
            assert any(s["present"] for s in stems)

            # Le stem est servi en FLAC sous URL signée, sans session.
            blob = await client.get(stems[0]["url"], headers={"Cookie": ""})
            assert blob.status_code == 200
            assert blob.content[:4] == b"fLaC"

            # Signature falsifiée → 403.
            bad_url = stems[0]["url"].rsplit("sig=", 1)[0] + "sig=" + "0" * 64
            assert (await client.get(bad_url)).status_code == 403

            detail = (await client.get(f"/api/v1/tracks/{track_id}")).json()
            assert detail["status"] == "ready"
            assert detail["asset"]["codec"] == "mp3"
            assert detail["asset"]["channels"] == 2

            # M2 : une partition est produite et servie dans les 4 formats.
            score = detail["score"]
            assert score is not None and score["note_count"] > 0
            orph = await client.get(score["urls"]["orph"], headers={"Cookie": ""})
            assert orph.status_code == 200 and orph.content[4:8] == b"ORPH"
            xml = await client.get(score["urls"]["musicxml"], headers={"Cookie": ""})
            assert b"score-partwise" in xml.content
            midi = await client.get(score["urls"]["midi"], headers={"Cookie": ""})
            assert midi.content[:4] == b"MThd"
            summary = (await client.get(score["urls"]["json"], headers={"Cookie": ""})).json()
            assert summary["ppq"] == 960 and summary["tracks"]

            # M3 : la grille d'accords est exposée puis corrigeable (SPEC §4.4).
            grid = (await client.get(f"/api/v1/tracks/{track_id}/chords")).json()
            assert "chords" in grid and "key" in grid

            bad = await client.patch(
                f"/api/v1/tracks/{track_id}/chords",
                json={"chords": [{"start_tick": 0, "end_tick": 960, "root": 0, "quality": "sus9"}]},
            )
            assert bad.status_code == 422

            edited = await client.patch(
                f"/api/v1/tracks/{track_id}/chords",
                json={
                    "chords": [
                        {"start_tick": 0, "end_tick": 1920, "root": 0, "quality": "maj"},
                        {
                            "start_tick": 1920,
                            "end_tick": 3840,
                            "root": 9,
                            "quality": "min7",
                            "bass": 4,
                        },
                    ]
                },
            )
            assert edited.status_code == 200, edited.text
            assert [c["label"] for c in edited.json()["chords"]] == ["C", "Am7/E"]

            # Les corrections persistent (les 4 formats ont été refabriqués).
            regrid = (await client.get(f"/api/v1/tracks/{track_id}/chords")).json()
            assert [c["label"] for c in regrid["chords"]] == ["C", "Am7/E"]
            detail2 = (await client.get(f"/api/v1/tracks/{track_id}")).json()
            orph2 = await client.get(detail2["score"]["urls"]["orph"], headers={"Cookie": ""})
            assert orph2.status_code == 200 and orph2.content[4:8] == b"ORPH"

            # Seconde analyse : la séparation vient du cache (SPEC §4.9).
            second = await client.post(f"/api/v1/tracks/{track_id}/analyze")
            job2_id = second.json()["job_id"]
            for _ in range(200):
                job2 = (await client.get(f"/api/v1/jobs/{job2_id}")).json()
                if job2["state"] in ("succeeded", "failed"):
                    break
                await asyncio.sleep(0.1)
            assert job2["state"] == "succeeded"
            assert {s["name"]: s["cached"] for s in job2["steps"]}["separate"] is True
