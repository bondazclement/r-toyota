"""Tests du squelette API : santé, métriques, authentification."""

import httpx
import pytest


async def test_health(client: httpx.AsyncClient) -> None:
    response = await client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "orphee-api"}


async def test_metrics_exposed(client: httpx.AsyncClient) -> None:
    await client.get("/health")
    response = await client.get("/metrics")
    assert response.status_code == 200
    assert "orphee_http_requests_total" in response.text


async def test_openapi_versioned(client: httpx.AsyncClient) -> None:
    response = await client.get("/api/v1/openapi.json")
    assert response.status_code == 200
    assert "/api/v1/auth/login" in response.json()["paths"]


async def test_login_flow(client: httpx.AsyncClient) -> None:
    # Sans authentification : 401.
    response = await client.get("/api/v1/auth/me")
    assert response.status_code == 401

    # Mauvais identifiants : 401.
    response = await client.post(
        "/api/v1/auth/login", json={"email": "clement@example.org", "password": "faux"}
    )
    assert response.status_code == 401

    # Bons identifiants : jeton + cookie HttpOnly.
    response = await client.post(
        "/api/v1/auth/login",
        json={"email": "clement@example.org", "password": "correct-horse"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    set_cookie = response.headers["set-cookie"]
    assert "orphee_session=" in set_cookie
    assert "HttpOnly" in set_cookie

    # Accès via jeton bearer.
    response = await client.get(
        "/api/v1/auth/me", headers={"Authorization": f"Bearer {body['access_token']}"}
    )
    assert response.status_code == 200
    assert response.json() == {"email": "clement@example.org"}

    # Accès via cookie de session (posé par le client httpx).
    response = await client.get("/api/v1/auth/me")
    assert response.status_code == 200

    # Logout : cookie effacé.
    response = await client.post("/api/v1/auth/logout")
    assert response.status_code == 204
    response = await client.get("/api/v1/auth/me")
    assert response.status_code == 401


async def test_invalid_token_rejected(client: httpx.AsyncClient) -> None:
    response = await client.get("/api/v1/auth/me", headers={"Authorization": "Bearer pas.un.jwt"})
    assert response.status_code == 401


async def test_non_ascii_credentials(test_env: None, monkeypatch: pytest.MonkeyPatch) -> None:
    """Identifiants accentués : 200 sur les bons, 401 (pas 500) sur les mauvais."""
    monkeypatch.setenv("ORPHEE_BOOTSTRAP_USER_EMAIL", "rené@example.org")
    monkeypatch.setenv("ORPHEE_BOOTSTRAP_USER_PASSWORD", "clémence-général")
    from app.config import get_settings
    from app.main import create_app

    get_settings.cache_clear()
    transport = httpx.ASGITransport(app=create_app())
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post(
            "/api/v1/auth/login",
            json={"email": "rené@example.org", "password": "clémence-général"},
        )
        assert response.status_code == 200
        response = await client.post(
            "/api/v1/auth/login", json={"email": "rené@example.org", "password": "fauxé"}
        )
        assert response.status_code == 401


def test_prod_requires_secret(monkeypatch: pytest.MonkeyPatch) -> None:
    """En prod, l'app refuse de démarrer sans ORPHEE_SECRET_KEY."""
    from app.config import get_settings
    from app.main import create_app

    monkeypatch.setenv("ORPHEE_ENV", "prod")
    monkeypatch.delenv("ORPHEE_SECRET_KEY", raising=False)
    get_settings.cache_clear()
    with pytest.raises(RuntimeError, match="ORPHEE_SECRET_KEY"):
        create_app()
    get_settings.cache_clear()
