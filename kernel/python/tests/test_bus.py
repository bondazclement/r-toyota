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
