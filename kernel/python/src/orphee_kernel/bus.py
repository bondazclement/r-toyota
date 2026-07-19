"""Bus de messages du kernel (SPEC §2.2).

Les modules publient et s'abonnent via l'interface `Transport` (un
``typing.Protocol``, SPEC §14.4) ; l'implémentation in-process est fournie ici.
Les transports socket UNIX (sbc/desktop) et WebSocket (server) viendront
derrière la même interface — les événements franchissant un processus sont
alors sérialisés avec `contracts/schemas/event.fbs`, dont la classe `Event`
est le miroir Python.
"""

from __future__ import annotations

import fnmatch
import time
from collections import deque
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Protocol, runtime_checkable


@dataclass(frozen=True, slots=True)
class Event:
    """Miroir de `orphee.Event` (event.fbs)."""

    topic: str
    source_module: str
    payload_type: str = ""
    payload: bytes = b""
    seq: int = 0
    ts_unix_us: int = 0


Handler = Callable[[Event], Awaitable[None]]


@runtime_checkable
class Transport(Protocol):
    """Interface de transport du bus — les modules ne voient que ceci."""

    async def publish(self, event: Event) -> None: ...

    def subscribe(self, topic_pattern: str, handler: Handler) -> Callable[[], None]:
        """S'abonne à un motif de topic (`job.progress`, `job.*`).

        Retourne une fonction de désabonnement.
        """
        ...


@dataclass
class _Subscription:
    pattern: str
    handler: Handler


class InProcessBus:
    """Bus asyncio in-process, livraison dans l'ordre des `seq`.

    Le bus horodate (`ts_unix_us`) et numérote (`seq`, monotone global) les
    événements à la publication. La livraison passe par une file drainée par
    un seul « draineur » à la fois : même si un handler suspend (await) pendant
    qu'un autre `publish` arrive, les abonnés observent toujours les événements
    en ordre de `seq` croissant. Un `publish` réentrant (depuis un handler) est
    mis en file et livré par le drain en cours, après l'événement courant.
    """

    def __init__(self) -> None:
        self._subscriptions: list[_Subscription] = []
        self._seq = 0
        self._queue: deque[Event] = deque()
        self._draining = False
        self.delivery_errors: list[tuple[Event, Exception]] = []

    def subscribe(self, topic_pattern: str, handler: Handler) -> Callable[[], None]:
        subscription = _Subscription(pattern=topic_pattern, handler=handler)
        self._subscriptions.append(subscription)

        def unsubscribe() -> None:
            if subscription in self._subscriptions:
                self._subscriptions.remove(subscription)

        return unsubscribe

    async def publish(self, event: Event) -> None:
        # Pas d'await entre l'incrément et l'enfilage : atomique sous asyncio.
        self._seq += 1
        self._queue.append(
            Event(
                topic=event.topic,
                source_module=event.source_module,
                payload_type=event.payload_type,
                payload=event.payload,
                seq=self._seq,
                ts_unix_us=time.time_ns() // 1_000,
            )
        )
        if self._draining:
            return  # un drain est déjà en cours, il livrera cet événement
        self._draining = True
        try:
            while self._queue:
                stamped = self._queue.popleft()
                for subscription in list(self._subscriptions):
                    if fnmatch.fnmatchcase(stamped.topic, subscription.pattern):
                        try:
                            await subscription.handler(stamped)
                        except Exception as exc:  # noqa: BLE001 — un abonné ne casse pas le bus
                            self.delivery_errors.append((stamped, exc))
        finally:
            self._draining = False
