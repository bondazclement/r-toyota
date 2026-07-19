"""Application d'un profil de dégradation (SPEC §7.1 `profiles.mcu`).

Le même instrument existe en version studio (multi-couches, 48 kHz, f32) et en
version contrainte (ex. mcu : 2 couches, 22 050 Hz, s16) générée ici :

- couches réduites à `max_layers` (on garde celles qui couvrent le plus de
  vélocités, puis on ré-étale leurs bornes pour couvrir 0-127) ;
- round-robin replié (premier index) si `round_robin = false` ;
- échantillons ré-échantillonnés + convertis, boucles recalées au même ratio.
"""

from __future__ import annotations

import shutil
from pathlib import Path

from orph_inst.model import Layer, Loop, Orphinst, Profile, Zone

_SUBTYPES = {"pcm_f32": "FLOAT", "pcm_s16": "PCM_16", "pcm_s24": "PCM_24"}


def apply_profile(model: Orphinst, package_dir: Path, out_dir: Path, name: str) -> Orphinst:
    """Écrit dans `out_dir` le paquet dégradé selon `model.profiles[name]`."""
    if name not in model.profiles:
        raise ValueError(f"profil inconnu : {name!r} (déclarés : {sorted(model.profiles)})")
    profile = model.profiles[name]

    layers = _select_layers(model.layers, profile)
    out_dir.mkdir(parents=True, exist_ok=True)
    if out_dir.resolve() == package_dir.resolve():
        raise ValueError("le dossier de sortie doit différer du paquet source")

    converted: dict[str, tuple[str, float]] = {}  # sample source → (chemin, ratio)
    new_layers: list[Layer] = []
    for layer in layers:
        new_zones: list[Zone] = []
        for zone in layer.zones:
            if zone.sample not in converted:
                converted[zone.sample] = _convert_sample(
                    package_dir / zone.sample, out_dir, zone.sample, profile
                )
            new_path, ratio = converted[zone.sample]
            new_zones.append(
                zone.model_copy(
                    update={
                        "sample": new_path,
                        "loop": Loop(
                            start=round(zone.loop.start * ratio),
                            end=round(zone.loop.end * ratio),
                            mode=zone.loop.mode,
                        ),
                    }
                )
            )
        new_layers.append(layer.model_copy(update={"zones": new_zones}))

    degraded = model.model_copy(
        update={
            "instrument": model.instrument.model_copy(
                update={"id": f"{model.instrument.id}.{name}"}
            ),
            "layers": new_layers,
            "profiles": {},
        }
    )
    (out_dir / "instrument.orphinst.toml").write_bytes(degraded.to_toml_bytes())
    return degraded


def _select_layers(layers: list[Layer], profile: Profile) -> list[Layer]:
    kept = layers
    if not profile.round_robin:
        kept = [layer for layer in kept if layer.round_robin == 1] or [kept[0]]
    if len(kept) > profile.max_layers:
        # Les couches couvrant la plus large plage de vélocités d'abord.
        kept = sorted(
            kept, key=lambda la: la.velocity_range[1] - la.velocity_range[0], reverse=True
        )[: profile.max_layers]
        kept.sort(key=lambda la: la.velocity_range[0])
    # Ré-étalement : les bornes conservées doivent couvrir 0-127 sans trou.
    spread: list[Layer] = []
    for index, layer in enumerate(sorted(kept, key=lambda la: la.velocity_range[0])):
        lo = 0 if index == 0 else spread[-1].velocity_range[1] + 1
        hi = 127 if index == len(kept) - 1 else max(layer.velocity_range[1], lo)
        spread.append(layer.model_copy(update={"velocity_range": (lo, hi)}))
    return spread


def _convert_sample(
    source: Path, out_dir: Path, relative: str, profile: Profile
) -> tuple[str, float]:
    """Ré-échantillonne + reformate un échantillon ; renvoie (chemin, ratio)."""
    import numpy as np
    import soundfile
    from scipy.signal import resample_poly

    target = out_dir / relative
    target.parent.mkdir(parents=True, exist_ok=True)

    data, rate = soundfile.read(source, dtype="float32", always_2d=True)
    if rate == profile.sample_rate:
        if profile.sample_format == "pcm_f32":
            shutil.copyfile(source, target)
            return relative, 1.0
        resampled = data
    else:
        from math import gcd

        divisor = gcd(profile.sample_rate, rate)
        resampled = resample_poly(
            data, profile.sample_rate // divisor, rate // divisor, axis=0
        ).astype(np.float32)
    soundfile.write(
        target, resampled, profile.sample_rate, subtype=_SUBTYPES[profile.sample_format]
    )
    return relative, profile.sample_rate / rate
