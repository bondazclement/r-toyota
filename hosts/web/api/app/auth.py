"""Authentification (SPEC §11) : cookie de session HttpOnly + JWT court terme.

M0 : un seul utilisateur, amorcé par variables d'environnement
(ORPHEE_BOOTSTRAP_USER_EMAIL / _PASSWORD). Le modèle de données est déjà
multi-utilisateur ; le passage aux comptes en base ne change pas cette API.
"""

from __future__ import annotations

import hmac
import time
import uuid
from typing import Annotated, Any, Literal

import jwt
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel

from app.config import Settings, get_settings

SESSION_COOKIE = "orphee_session"
_ALGORITHM = "HS256"

router = APIRouter(prefix="/auth", tags=["auth"])


class LoginRequest(BaseModel):
    email: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int


class CurrentUser(BaseModel):
    email: str


def _make_token(settings: Settings, email: str, kind: Literal["access", "session"]) -> str:
    ttl = settings.access_token_ttl_seconds if kind == "access" else settings.session_ttl_seconds
    now = int(time.time())
    payload = {
        "sub": email,
        "kind": kind,
        "iat": now,
        "exp": now + ttl,
        "jti": str(uuid.uuid4()),
    }
    return jwt.encode(payload, settings.require_secret(), algorithm=_ALGORITHM)


def _decode_token(settings: Settings, token: str) -> dict[str, Any]:
    try:
        return jwt.decode(token, settings.require_secret(), algorithms=[_ALGORITHM])
    except jwt.InvalidTokenError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "jeton invalide ou expiré") from exc


def _check_bootstrap_user(settings: Settings, email: str, password: str) -> bool:
    expected_email = settings.bootstrap_user_email
    expected_password = settings.bootstrap_user_password.get_secret_value()
    if not expected_email or not expected_password:
        return False
    # compare_digest sur str exige de l'ASCII pur ; on compare les octets UTF-8
    # pour accepter e-mails et mots de passe accentués sans TypeError.
    return hmac.compare_digest(email.encode(), expected_email.encode()) and hmac.compare_digest(
        password.encode(), expected_password.encode()
    )


def current_user(
    request: Request, settings: Annotated[Settings, Depends(get_settings)]
) -> CurrentUser:
    """Dépendance : Authorization Bearer (access) ou cookie de session."""
    authorization = request.headers.get("Authorization", "")
    if authorization.startswith("Bearer "):
        payload = _decode_token(settings, authorization.removeprefix("Bearer "))
        if payload.get("kind") != "access":
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "type de jeton inattendu")
        return CurrentUser(email=str(payload["sub"]))

    session_token = request.cookies.get(SESSION_COOKIE)
    if session_token:
        payload = _decode_token(settings, session_token)
        if payload.get("kind") != "session":
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "type de jeton inattendu")
        return CurrentUser(email=str(payload["sub"]))

    raise HTTPException(status.HTTP_401_UNAUTHORIZED, "authentification requise")


@router.post("/login", response_model=TokenResponse)
def login(
    body: LoginRequest,
    response: Response,
    settings: Annotated[Settings, Depends(get_settings)],
) -> TokenResponse:
    if not _check_bootstrap_user(settings, body.email, body.password):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "identifiants invalides")

    response.set_cookie(
        SESSION_COOKIE,
        _make_token(settings, body.email, "session"),
        max_age=settings.session_ttl_seconds,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/",
    )
    return TokenResponse(
        access_token=_make_token(settings, body.email, "access"),
        expires_in=settings.access_token_ttl_seconds,
    )


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(response: Response) -> None:
    response.delete_cookie(SESSION_COOKIE, path="/")


@router.get("/me", response_model=CurrentUser)
def me(user: Annotated[CurrentUser, Depends(current_user)]) -> CurrentUser:
    return user
