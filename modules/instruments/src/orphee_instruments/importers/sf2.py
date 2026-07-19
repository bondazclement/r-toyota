"""Import SF2 → `.orphinst` (SPEC §7.2) — sur le parseur maison `sf2parse`.

Deux usages :

- `list_presets` : métadonnées seules (amorçage du corpus — l'indexation rend
  les presets via FluidSynth directement depuis le .sf2, sans extraction) ;
- `import_preset` : conversion complète d'un preset en paquet `.orphinst`
  (échantillons extraits en WAV, zones/couches/boucles reconstruites).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from orph_inst.model import Envelope, InstrumentMeta, Layer, Loop, Orphinst, Zone

from orphee_instruments.importers.sf2parse import Sf2Soundfont, parse_sf2
from orphee_instruments.taxonomy import gm_family, slugify


@dataclass(frozen=True)
class Sf2Preset:
    bank: int
    program: int
    name: str
    family: str


def list_presets(sf2_path: Path) -> list[Sf2Preset]:
    """Presets (bank, program, nom, famille GM) d'une soundfont."""
    soundfont = parse_sf2(sf2_path)
    return sorted(
        (
            Sf2Preset(
                bank=preset.bank,
                program=preset.program,
                name=preset.name,
                family=gm_family(preset.bank, preset.program),
            )
            for preset in soundfont.presets
        ),
        key=lambda p: (p.bank, p.program),
    )


def import_preset(
    sf2_path: Path,
    bank: int,
    program: int,
    out_dir: Path,
    license_name: str,
    library_slug: str = "",
) -> Orphinst:
    """Extrait un preset en paquet `.orphinst` complet sous `out_dir`."""
    import numpy as np
    import soundfile

    soundfont = parse_sf2(sf2_path)
    preset = next((p for p in soundfont.presets if p.bank == bank and p.program == program), None)
    if preset is None:
        raise ValueError(f"preset {bank}:{program} absent de {sf2_path.name}")

    slug = library_slug or slugify(sf2_path.stem)
    (out_dir / "samples").mkdir(parents=True, exist_ok=True)

    zones: list[tuple[tuple[int, int], Zone]] = []  # (plage vélocité, zone)
    exported: dict[int, str] = {}
    for sf2_zone in soundfont.preset_zones(bank, program):
        header = soundfont.samples[sf2_zone.sample_index]
        if header.in_rom or header.end <= header.start:
            continue
        if sf2_zone.sample_index not in exported:
            relative = f"samples/{slugify(header.name)}.wav"
            data = np.frombuffer(soundfont.sample_pcm(sf2_zone.sample_index), dtype="<i2")
            soundfile.write(out_dir / relative, data, header.sample_rate, subtype="PCM_16")
            exported[sf2_zone.sample_index] = relative

        root = sf2_zone.root_key if sf2_zone.root_key is not None else header.original_pitch
        if root > 127:  # convention « unpitched »
            root = 60
        loop = Loop()
        loop_start = header.start_loop - header.start
        loop_end = header.end_loop - header.start
        if sf2_zone.loop_enabled and loop_end > loop_start >= 0:
            loop = Loop(start=loop_start, end=loop_end, mode="forward")
        fine = header.pitch_correction + sf2_zone.fine_tune_cents
        zones.append(
            (
                (sf2_zone.vel_lo, sf2_zone.vel_hi),
                Zone(
                    key_range=(sf2_zone.key_lo, sf2_zone.key_hi),
                    root_key=root,
                    sample=exported[sf2_zone.sample_index],
                    loop=loop,
                    fine_tune_cents=max(-1200, min(1200, fine)),
                ),
            )
        )
    if not zones:
        raise ValueError(f"preset {bank}:{program} sans zone exploitable")

    by_velocity: dict[tuple[int, int], list[Zone]] = {}
    for velocity, zone in zones:
        by_velocity.setdefault(velocity, []).append(zone)
    layers = [
        Layer(velocity_range=velocity, zones=layer_zones)
        for velocity, layer_zones in sorted(by_velocity.items())
    ]
    model = Orphinst(
        instrument=InstrumentMeta(
            id=f"{slug}.{slugify(preset.name)}",
            name=preset.name,
            family=gm_family(bank, program),
            license=license_name,
        ),
        layers=layers,
        envelope=_envelope_of(soundfont),
    )
    (out_dir / "instrument.orphinst.toml").write_bytes(model.to_toml_bytes())
    return model


def _envelope_of(soundfont: Sf2Soundfont) -> Envelope:
    if not soundfont.envelope_seconds:
        return Envelope(attack=0.001, decay=0.1, sustain=1.0, release=0.25)
    values = list(soundfont.envelope_seconds.values())
    count = len(values)
    return Envelope(
        attack=max(0.0, min(60.0, sum(v[0] for v in values) / count)),
        decay=max(0.0, min(60.0, sum(v[1] for v in values) / count)),
        sustain=1.0,
        release=max(0.0, min(60.0, sum(v[2] for v in values) / count)),
    )
