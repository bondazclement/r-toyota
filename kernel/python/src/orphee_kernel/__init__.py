"""Kernel Orphée — découverte, cycle de vie, bus de messages, registry (SPEC §2).

Les modules sont écrits contre les interfaces de ce paquet, jamais contre un
transport (SPEC §2.2).
"""

from orphee_kernel.bus import Event, InProcessBus, Transport
from orphee_kernel.manifest import ModuleManifest, load_manifest
from orphee_kernel.registry import KernelError, Registry
from orphee_kernel.targets import Target

__all__ = [
    "Event",
    "InProcessBus",
    "KernelError",
    "ModuleManifest",
    "Registry",
    "Target",
    "Transport",
    "load_manifest",
]
