"""Gabarit de module Orphée : logique minimale + publication sur le bus."""

from orphee_kernel.bus import Event, Transport

MODULE_ID = "orphee.template"


def echo(text: str) -> str:
    """Capacité `example.echo` : identité, sert de logique de démonstration."""
    return text


async def run(bus: Transport, text: str) -> str:
    """Point d'entrée du module : traite `text` et notifie le bus."""
    result = echo(text)
    await bus.publish(
        Event(
            topic="example.echoed",
            source_module=MODULE_ID,
            payload_type="str",
            payload=result.encode("utf-8"),
        )
    )
    return result
