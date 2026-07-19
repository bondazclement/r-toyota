"""JobQueue — capacité `compute.jobs` (SPEC §3.3, M1-3.1).

Deux implémentations derrière le même Protocol :
- SyncJobQueue : exécution immédiate dans le processus (repli déterministe,
  utilisé par les tests et le mode mono-processus) ;
- RqJobQueue : Redis + RQ (serveur), importée paresseusement (extra `rq`).
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, Protocol, runtime_checkable


@runtime_checkable
class JobQueue(Protocol):
    def enqueue(self, func: Callable[..., Any], *args: Any, job_id: str, **kwargs: Any) -> None:
        """Planifie l'exécution de `func(*args, **kwargs)` sous l'identifiant donné."""
        ...


class SyncJobQueue:
    """Exécute immédiatement, en capturant l'exception éventuelle."""

    def __init__(self) -> None:
        self.errors: dict[str, BaseException] = {}

    def enqueue(self, func: Callable[..., Any], *args: Any, job_id: str, **kwargs: Any) -> None:
        try:
            func(*args, **kwargs)
        except Exception as exc:  # noqa: BLE001 — l'échec vit dans l'état du job, pas ici
            self.errors[job_id] = exc


class RqJobQueue:
    """File RQ sur Redis. `redis_url` ex. redis://localhost:6379/0."""

    def __init__(self, redis_url: str, queue_name: str = "orphee") -> None:
        import redis
        from rq import Queue

        self._queue = Queue(queue_name, connection=redis.from_url(redis_url))

    def enqueue(self, func: Callable[..., Any], *args: Any, job_id: str, **kwargs: Any) -> None:
        self._queue.enqueue(func, *args, job_id=job_id, job_timeout=3600, **kwargs)
