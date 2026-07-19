"""Rate limiting en fenêtre glissante par IP (SPEC §11).

Implémentation en mémoire, adaptée au déploiement mono-processus actuel ;
à répartir (Redis) si l'API passe en multi-instances.
"""

from __future__ import annotations

import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request, status


class SlidingWindowLimiter:
    def __init__(self, limit: int, window_s: float = 60.0) -> None:
        self.limit = limit
        self.window_s = window_s
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str) -> None:
        now = time.monotonic()
        hits = self._hits[key]
        while hits and now - hits[0] > self.window_s:
            hits.popleft()
        if len(hits) >= self.limit:
            raise HTTPException(
                status.HTTP_429_TOO_MANY_REQUESTS,
                "trop de requêtes — réessayer dans une minute",
            )
        hits.append(now)


def client_ip(request: Request) -> str:
    # Derrière Caddy, l'IP réelle arrive en X-Forwarded-For (premier élément).
    forwarded = request.headers.get("X-Forwarded-For", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "?"
