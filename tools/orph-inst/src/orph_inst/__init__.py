"""Outillage du format d'instrument `.orphinst` (SPEC §7.1)."""

from orph_inst.compile import (
    INSTRUMENT_FILE_IDENTIFIER,
    compile_orphinst,
    decompile_orphinst,
)
from orph_inst.model import (
    Envelope,
    InstrumentMeta,
    Layer,
    Loop,
    Orphinst,
    Profile,
    Zone,
)
from orph_inst.profile import apply_profile

__all__ = [
    "INSTRUMENT_FILE_IDENTIFIER",
    "Envelope",
    "InstrumentMeta",
    "Layer",
    "Loop",
    "Orphinst",
    "Profile",
    "Zone",
    "apply_profile",
    "compile_orphinst",
    "decompile_orphinst",
]
