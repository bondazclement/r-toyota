from collections.abc import AsyncIterator, Iterator

import httpx
import pytest
from app.config import get_settings
from app.main import create_app


@pytest.fixture
def test_env(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setenv("ORPHEE_ENV", "test")
    monkeypatch.setenv("ORPHEE_SECRET_KEY", "secret-de-test-uniquement")
    monkeypatch.setenv("ORPHEE_BOOTSTRAP_USER_EMAIL", "clement@example.org")
    monkeypatch.setenv("ORPHEE_BOOTSTRAP_USER_PASSWORD", "correct-horse")
    monkeypatch.setenv("ORPHEE_COOKIE_SECURE", "false")
    monkeypatch.setenv("ORPHEE_LOG_JSON", "false")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
async def client(test_env: None) -> AsyncIterator[httpx.AsyncClient]:
    app = create_app()
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as async_client:
        yield async_client
