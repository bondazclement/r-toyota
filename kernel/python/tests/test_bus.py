"""Tests du bus in-process : pub/sub, motifs, isolation des erreurs d'abonnés."""

from orphee_kernel.bus import Event, InProcessBus


async def test_publish_subscribe_roundtrip() -> None:
    bus = InProcessBus()
    received: list[Event] = []

    async def handler(event: Event) -> None:
        received.append(event)

    bus.subscribe("job.progress", handler)
    await bus.publish(Event(topic="job.progress", source_module="orphee.test", payload=b"\x01"))
    await bus.publish(Event(topic="job.done", source_module="orphee.test"))

    assert len(received) == 1
    assert received[0].topic == "job.progress"
    assert received[0].payload == b"\x01"
    assert received[0].seq == 1
    assert received[0].ts_unix_us > 0


async def test_wildcard_and_ordering() -> None:
    bus = InProcessBus()
    topics: list[tuple[str, int]] = []

    async def handler(event: Event) -> None:
        topics.append((event.topic, event.seq))

    bus.subscribe("job.*", handler)
    await bus.publish(Event(topic="job.started", source_module="m"))
    await bus.publish(Event(topic="job.progress", source_module="m"))
    await bus.publish(Event(topic="score.updated", source_module="m"))

    assert topics == [("job.started", 1), ("job.progress", 2)]


async def test_unsubscribe() -> None:
    bus = InProcessBus()
    count = 0

    async def handler(event: Event) -> None:
        nonlocal count
        count += 1

    unsubscribe = bus.subscribe("t.x", handler)
    await bus.publish(Event(topic="t.x", source_module="m"))
    unsubscribe()
    await bus.publish(Event(topic="t.x", source_module="m"))
    assert count == 1


async def test_concurrent_publishes_delivered_in_seq_order() -> None:
    """Un handler qui suspend ne doit pas laisser un publish concurrent doubler."""
    import asyncio

    bus = InProcessBus()
    seen: list[int] = []
    gate: asyncio.Event = asyncio.Event()

    async def slow_handler(event: Event) -> None:
        seen.append(event.seq)
        if event.seq == 1:
            await gate.wait()  # suspend pendant qu'un autre publish arrive

    bus.subscribe("t.*", slow_handler)

    async def unblock() -> None:
        await asyncio.sleep(0)
        gate.set()

    await asyncio.gather(
        bus.publish(Event(topic="t.a", source_module="m")),
        bus.publish(Event(topic="t.b", source_module="m")),
        unblock(),
    )
    assert seen == [1, 2]


async def test_reentrant_publish_from_handler() -> None:
    """Un publish depuis un handler est livré après l'événement courant."""
    bus = InProcessBus()
    order: list[str] = []

    async def relay(event: Event) -> None:
        order.append(event.topic)
        if event.topic == "a":
            await bus.publish(Event(topic="b", source_module="m"))

    bus.subscribe("*", relay)
    await bus.publish(Event(topic="a", source_module="m"))
    assert order == ["a", "b"]


async def test_failing_handler_does_not_break_bus() -> None:
    bus = InProcessBus()
    delivered: list[str] = []

    async def bad_handler(event: Event) -> None:
        raise RuntimeError("boom")

    async def good_handler(event: Event) -> None:
        delivered.append(event.topic)

    bus.subscribe("t.x", bad_handler)
    bus.subscribe("t.x", good_handler)
    await bus.publish(Event(topic="t.x", source_module="m"))

    assert delivered == ["t.x"]
    assert len(bus.delivery_errors) == 1
