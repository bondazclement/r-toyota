"""Cibles d'exécution d'Orphée (SPEC §1.1)."""

from enum import StrEnum


class Target(StrEnum):
    SERVER = "server"
    DESKTOP = "desktop"
    SBC = "sbc"
    MCU = "mcu"
    WASM = "wasm"
