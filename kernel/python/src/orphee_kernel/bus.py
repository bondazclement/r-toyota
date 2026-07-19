"""Bus de messages du kernel (SPEC §2.2).

Les modules publient et s'abonnent via l'interface `Transport` ; l'implémentation
in-process est fournie ici. Les transports socket UNIX (sbc/desktop) et
WebSocket (server) viendront derrière la même interface — les événements
franchissant un processus sont alors sérialisés avec `contracts/schemas/event.fbs`,
dont la classe `Event` est le miroir Python.
"""

from __future__ import annotations

import asyncio
import fnmatch
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass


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


class Transport:
    """Interface de transport du bus — les modules ne voient que ceci."""

    async def publish(self, event: Event) -> None:
        raise NotImplementedError

    def subscribe(self, topic_pattern: str, handler: Handler) -> Callable[[], None]:
        """S'abonne à un motif de topic (`job.progress`, `job.*`).

        Retourne une fonction de désabonnement.
        """
        raise NotImplementedError


@dataclass
class _Subscription:
    pattern: str
    handler: Handler


class InProcessBus(Transport):
    """Bus asyncio in-process : livraison séquentielle, ordre de publication.

    Le bus horodate (`ts_unix_us`) et numérote (`seq`, monotone global) les
    événements à la publication.
    """

    def __init__(self) -> None:
        self._subscriptions: list[_Subscription] = []
        self._seq = 0
        self._lock = asyncio.Lock()
        self.delivery_errors: list[tuple[Event, Exception]] = []

    def subscribe(self, topic_pattern: str, handler: Handler) -> Callable[[], None]:
        subscription = _Subscription(pattern=topic_pattern, handler=handler)
        self._subscriptions.append(subscription)

        def unsubscribe() -> None:
            if subscription in self._subscriptions:
                self._subscriptions.remove(subscription)

        return unsubscribe

    async def publish(self, event: Event) -> None:
        async with self._lock:
            self._seq += 1
            stamped = Event(
                topic=event.topic,
                source_module=event.source_module,
                payload_type=event.payload_type,
                payload=event.payload,
                seq=self._seq,
                ts_unix_us=time.time_ns() // 1_000,
            )
        for subscription in list(self._subscriptions):
            if fnmatch.fnmatchcase(stamped.topic, subscription.pattern):
                try:
                    await subscription.handler(stamped)
                except Exception as exc:  # noqa: BLE001 — un abonné ne casse pas le bus
                    self.delivery_errors.append((stamped, exc))
