"""Compilation `.orphinst` : TOML (modèle pydantic) ↔ FlatBuffers (SPEC §7.1).

Round-trip garanti : `decompile(compile(x)) == x` au niveau du modèle.
Les temps d'enveloppe passent en millisecondes entières (le TOML canonique
est donc lui-même quantifié à la milliseconde, ce que la validation impose).
"""

from __future__ import annotations

import flatbuffers
from orphee_contracts.gen import instrument_generated as ig

from orph_inst.model import (
    EngineKind,
    Envelope,
    InstrumentMeta,
    Layer,
    Loop,
    LoopModeName,
    Orphinst,
    Profile,
    SampleFormatName,
    Zone,
)

INSTRUMENT_FILE_IDENTIFIER = b"OINS"
FORMAT_VERSION = 1

_ENGINES: tuple[EngineKind, ...] = ("sampler", "wavetable", "physical", "fm")
_LOOP_MODES: tuple[LoopModeName, ...] = ("off", "forward", "ping_pong")
_SAMPLE_FORMATS: tuple[SampleFormatName, ...] = ("pcm_f32", "pcm_s16", "pcm_s24")

_Q15 = 32767


def compile_orphinst(model: Orphinst) -> bytes:
    """Sérialise le modèle vers le binaire FlatBuffers (identifiant OINS)."""
    builder = flatbuffers.Builder(2048)

    layer_refs = []
    for layer in model.layers:
        zone_refs = []
        for zone in layer.zones:
            sample_ref = builder.CreateString(zone.sample)
            ig.ZoneStart(builder)
            ig.ZoneAddKeyLo(builder, zone.key_range[0])
            ig.ZoneAddKeyHi(builder, zone.key_range[1])
            ig.ZoneAddRootKey(builder, zone.root_key)
            ig.ZoneAddSample(builder, sample_ref)
            ig.ZoneAddLoopStart(builder, zone.loop.start)
            ig.ZoneAddLoopEnd(builder, zone.loop.end)
            ig.ZoneAddLoopMode(builder, _LOOP_MODES.index(zone.loop.mode))
            ig.ZoneAddFineTuneCents(builder, zone.fine_tune_cents)
            ig.ZoneAddGainCentiDb(builder, zone.gain_centi_db)
            zone_refs.append(ig.ZoneEnd(builder))

        ig.LayerStartZonesVector(builder, len(zone_refs))
        for ref in reversed(zone_refs):
            builder.PrependUOffsetTRelative(ref)
        zones_ref = builder.EndVector()

        ig.LayerStart(builder)
        ig.LayerAddVelLo(builder, layer.velocity_range[0])
        ig.LayerAddVelHi(builder, layer.velocity_range[1])
        ig.LayerAddRoundRobin(builder, layer.round_robin)
        ig.LayerAddZones(builder, zones_ref)
        layer_refs.append(ig.LayerEnd(builder))

    ig.InstrumentStartLayersVector(builder, len(layer_refs))
    for ref in reversed(layer_refs):
        builder.PrependUOffsetTRelative(ref)
    layers_ref = builder.EndVector()

    profile_refs = []
    for name in sorted(model.profiles):
        profile = model.profiles[name]
        name_ref = builder.CreateString(name)
        ig.ProfileStart(builder)
        ig.ProfileAddName(builder, name_ref)
        ig.ProfileAddMaxLayers(builder, profile.max_layers)
        ig.ProfileAddSampleRate(builder, profile.sample_rate)
        ig.ProfileAddSampleFormat(builder, _SAMPLE_FORMATS.index(profile.sample_format))
        ig.ProfileAddRoundRobin(builder, profile.round_robin)
        profile_refs.append(ig.ProfileEnd(builder))

    profiles_ref = None
    if profile_refs:
        ig.InstrumentStartProfilesVector(builder, len(profile_refs))
        for ref in reversed(profile_refs):
            builder.PrependUOffsetTRelative(ref)
        profiles_ref = builder.EndVector()

    id_ref = builder.CreateString(model.instrument.id)
    name_ref = builder.CreateString(model.instrument.name)
    family_ref = builder.CreateString(model.instrument.family)
    license_ref = builder.CreateString(model.instrument.license)

    ig.EnvelopeStart(builder)
    ig.EnvelopeAddAttackMs(builder, _to_ms(model.envelope.attack))
    ig.EnvelopeAddDecayMs(builder, _to_ms(model.envelope.decay))
    ig.EnvelopeAddSustainQ15(builder, round(model.envelope.sustain * _Q15))
    ig.EnvelopeAddReleaseMs(builder, _to_ms(model.envelope.release))
    envelope_ref = ig.EnvelopeEnd(builder)

    ig.InstrumentStart(builder)
    ig.InstrumentAddFormatVersion(builder, FORMAT_VERSION)
    ig.InstrumentAddId(builder, id_ref)
    ig.InstrumentAddName(builder, name_ref)
    ig.InstrumentAddFamily(builder, family_ref)
    ig.InstrumentAddLicense(builder, license_ref)
    ig.InstrumentAddEngine(builder, _ENGINES.index(model.instrument.engine))
    ig.InstrumentAddLayers(builder, layers_ref)
    ig.InstrumentAddEnvelope(builder, envelope_ref)
    if profiles_ref is not None:
        ig.InstrumentAddProfiles(builder, profiles_ref)
    root = ig.InstrumentEnd(builder)
    builder.Finish(root, file_identifier=INSTRUMENT_FILE_IDENTIFIER)
    return bytes(builder.Output())


def decompile_orphinst(raw: bytes) -> Orphinst:
    """Relit le binaire vers le modèle pydantic (validation incluse)."""
    if len(raw) < 8 or raw[4:8] != INSTRUMENT_FILE_IDENTIFIER:
        raise ValueError("identifiant de fichier OINS absent")
    root = ig.Instrument.GetRootAs(raw, 0)
    if root.FormatVersion() != FORMAT_VERSION:
        raise ValueError(f"format_version inconnu : {root.FormatVersion()}")

    layers: list[Layer] = []
    for layer_index in range(root.LayersLength()):
        layer = root.Layers(layer_index)
        zones: list[Zone] = []
        for zone_index in range(layer.ZonesLength()):
            zone = layer.Zones(zone_index)
            zones.append(
                Zone(
                    key_range=(zone.KeyLo(), zone.KeyHi()),
                    root_key=zone.RootKey(),
                    sample=zone.Sample().decode(),
                    loop=Loop(
                        start=zone.LoopStart(),
                        end=zone.LoopEnd(),
                        mode=_LOOP_MODES[zone.LoopMode()],
                    ),
                    fine_tune_cents=zone.FineTuneCents(),
                    gain_centi_db=zone.GainCentiDb(),
                )
            )
        layers.append(
            Layer(
                velocity_range=(layer.VelLo(), layer.VelHi()),
                round_robin=layer.RoundRobin(),
                zones=zones,
            )
        )

    profiles: dict[str, Profile] = {}
    for index in range(root.ProfilesLength()):
        profile = root.Profiles(index)
        profiles[profile.Name().decode()] = Profile(
            max_layers=profile.MaxLayers(),
            sample_rate=profile.SampleRate(),
            sample_format=_SAMPLE_FORMATS[profile.SampleFormat()],
            round_robin=profile.RoundRobin(),
        )

    envelope = root.Envelope()
    return Orphinst(
        instrument=InstrumentMeta(
            id=root.Id().decode(),
            name=root.Name().decode(),
            family=root.Family().decode(),
            license=root.License().decode(),
            engine=_ENGINES[root.Engine()],
        ),
        layers=layers,
        envelope=Envelope(
            attack=envelope.AttackMs() / 1000.0,
            decay=envelope.DecayMs() / 1000.0,
            sustain=envelope.SustainQ15() / _Q15,
            release=envelope.ReleaseMs() / 1000.0,
        ),
        profiles=profiles,
    )


def _to_ms(seconds: float) -> int:
    return round(seconds * 1000.0)
