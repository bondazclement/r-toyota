import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from orphee_kernel.bus import Event, InProcessBus
from orphee_template import echo, run


def test_echo() -> None:
    assert echo("orphée") == "orphée"


async def test_run_publishes_event() -> None:
    bus = InProcessBus()
    events: list[Event] = []

    async def capture(event: Event) -> None:
        events.append(event)

    bus.subscribe("example.*", capture)
    result = await run(bus, "bonjour")

    assert result == "bonjour"
    assert len(events) == 1
    assert events[0].source_module == "orphee.template"
    assert events[0].payload == b"bonjour"
