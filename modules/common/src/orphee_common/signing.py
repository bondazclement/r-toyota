"""Signatures HMAC d'URLs à expiration (stems, prévisualisations — M1-1.3)."""

from __future__ import annotations

import hashlib
import hmac
import time


def make_signature(secret: str, resource: str, expires_at: int) -> str:
    payload = f"{resource}:{expires_at}".encode()
    return hmac.new(secret.encode(), payload, hashlib.sha256).hexdigest()


def verify_signature(secret: str, resource: str, expires_at: int, signature: str) -> bool:
    if expires_at < int(time.time()):
        return False
    expected = make_signature(secret, resource, expires_at)
    return hmac.compare_digest(expected, signature)
