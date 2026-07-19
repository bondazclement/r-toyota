"""Parseur SoundFont 2 maison (SPEC §7.2) — lecture seule, licence propre.

`sf2utils` est GPLv3+ (copyleft fort, exclu par SPEC §12) : ce module lit
directement la structure « hydra » du RIFF sfbk, qui est publiquement
documentée (SoundFont Technical Specification 2.04). Sous-ensemble suffisant
pour l'import : presets, zones (plages clavier/vélocité), échantillons
(boucles, hauteur d'origine, données PCM 16 bits), enveloppe de volume.

Les modulateurs, effets et générateurs non listés sont ignorés.
"""

from __future__ import annotations

import struct
from dataclasses import dataclass, field
from pathlib import Path

# Générateurs SF2 (spec 2.04 §8.1.2) — sous-ensemble exploité.
_GEN_ATTACK_VOL_ENV = 34
_GEN_DECAY_VOL_ENV = 36
_GEN_SUSTAIN_VOL_ENV = 37
_GEN_RELEASE_VOL_ENV = 38
_GEN_INSTRUMENT = 41
_GEN_KEY_RANGE = 43
_GEN_VEL_RANGE = 44
_GEN_COARSE_TUNE = 51
_GEN_FINE_TUNE = 52
_GEN_SAMPLE_ID = 53
_GEN_SAMPLE_MODES = 54
_GEN_ROOT_KEY = 58

_ROM_FLAG = 0x8000


@dataclass(frozen=True)
class Sf2SampleHeader:
    name: str
    start: int  # en trames, absolu dans le chunk smpl
    end: int
    start_loop: int
    end_loop: int
    sample_rate: int
    original_pitch: int
    pitch_correction: int
    sample_type: int

    @property
    def in_rom(self) -> bool:
        return bool(self.sample_type & _ROM_FLAG)


@dataclass(frozen=True)
class Sf2Zone:
    """Zone d'instrument aplatie (générateurs globaux fusionnés)."""

    key_lo: int
    key_hi: int
    vel_lo: int
    vel_hi: int
    sample_index: int
    root_key: int | None
    fine_tune_cents: int
    loop_enabled: bool


@dataclass(frozen=True)
class Sf2PresetHeader:
    name: str
    program: int
    bank: int
    bag_start: int
    bag_end: int


@dataclass
class Sf2Soundfont:
    presets: list[Sf2PresetHeader]
    samples: list[Sf2SampleHeader]
    _path: Path
    _smpl_offset: int
    _pbags: list[tuple[int, int]]
    _pgens: list[tuple[int, int]]
    _instruments: list[tuple[str, int]]  # (nom, ibag_start)
    _ibags: list[tuple[int, int]]
    _igens: list[tuple[int, int]]
    envelope_seconds: dict[int, tuple[float, float, float]] = field(default_factory=dict)

    def preset_zones(self, bank: int, program: int) -> list[Sf2Zone]:
        """Zones jouables d'un preset (via ses instruments référencés)."""
        header = next((p for p in self.presets if p.bank == bank and p.program == program), None)
        if header is None:
            raise ValueError(f"preset {bank}:{program} absent")
        zones: list[Sf2Zone] = []
        for bag_index in range(header.bag_start, header.bag_end):
            for oper, amount in self._bag_gens(self._pbags, self._pgens, bag_index):
                if oper == _GEN_INSTRUMENT:
                    zones.extend(self._instrument_zones(amount))
        return zones

    def _bag_gens(
        self, bags: list[tuple[int, int]], gens: list[tuple[int, int]], index: int
    ) -> list[tuple[int, int]]:
        start = bags[index][0]
        end = bags[index + 1][0] if index + 1 < len(bags) else len(gens)
        return gens[start:end]

    def _instrument_zones(self, instrument_index: int) -> list[Sf2Zone]:
        if not 0 <= instrument_index < len(self._instruments) - 1:
            return []
        bag_start = self._instruments[instrument_index][1]
        bag_end = self._instruments[instrument_index + 1][1]
        zones: list[Sf2Zone] = []
        defaults: dict[int, int] = {}
        env: list[float] = [0.001, 0.1, 0.25]
        for bag_index in range(bag_start, bag_end):
            gens = dict(self._bag_gens(self._ibags, self._igens, bag_index))
            for oper, target in (
                (_GEN_ATTACK_VOL_ENV, 0),
                (_GEN_DECAY_VOL_ENV, 1),
                (_GEN_RELEASE_VOL_ENV, 2),
            ):
                if oper in gens:
                    timecents = struct.unpack("<h", struct.pack("<H", gens[oper]))[0]
                    env[target] = min(60.0, 2.0 ** (timecents / 1200.0))
            if _GEN_SAMPLE_ID not in gens:
                defaults = {**defaults, **gens}  # zone globale d'instrument
                continue
            merged = {**defaults, **gens}
            key_lo, key_hi = _range_of(merged.get(_GEN_KEY_RANGE), 0, 127)
            vel_lo, vel_hi = _range_of(merged.get(_GEN_VEL_RANGE), 0, 127)
            root = merged.get(_GEN_ROOT_KEY)
            coarse = _signed(merged.get(_GEN_COARSE_TUNE, 0))
            fine = _signed(merged.get(_GEN_FINE_TUNE, 0))
            modes = merged.get(_GEN_SAMPLE_MODES, 0) & 0x3
            zones.append(
                Sf2Zone(
                    key_lo=key_lo,
                    key_hi=key_hi,
                    vel_lo=vel_lo,
                    vel_hi=vel_hi,
                    sample_index=merged[_GEN_SAMPLE_ID],
                    root_key=root if root is not None and root <= 127 else None,
                    fine_tune_cents=coarse * 100 + fine,
                    loop_enabled=modes in (1, 3),
                )
            )
        self.envelope_seconds[instrument_index] = (env[0], env[1], env[2])
        return zones

    def sample_pcm(self, index: int) -> bytes:
        """Données PCM 16 bits little-endian d'un échantillon (mono)."""
        header = self.samples[index]
        with open(self._path, "rb") as handle:
            handle.seek(self._smpl_offset + header.start * 2)
            return handle.read((header.end - header.start) * 2)


def parse_sf2(path: Path) -> Sf2Soundfont:
    raw = path.read_bytes()
    if raw[:4] != b"RIFF" or raw[8:12] != b"sfbk":
        raise ValueError(f"{path.name} n'est pas une SoundFont (RIFF sfbk)")

    chunks: dict[bytes, tuple[int, int]] = {}
    smpl_offset = 0

    def walk(start: int, end: int) -> None:
        nonlocal smpl_offset
        position = start
        while position + 8 <= end:
            tag = raw[position : position + 4]
            size = struct.unpack_from("<I", raw, position + 4)[0]
            body = position + 8
            if tag == b"LIST":
                walk(body + 4, body + size)
            else:
                chunks[tag] = (body, size)
                if tag == b"smpl":
                    smpl_offset = body
            position = body + size + (size & 1)

    walk(12, len(raw))

    def records(tag: bytes, record_size: int) -> list[bytes]:
        if tag not in chunks:
            raise ValueError(f"chunk {tag.decode()} absent")
        offset, size = chunks[tag]
        return [raw[offset + i : offset + i + record_size] for i in range(0, size, record_size)]

    presets: list[Sf2PresetHeader] = []
    phdr = records(b"phdr", 38)
    for current, following in zip(phdr, phdr[1:], strict=False):
        name = current[:20].split(b"\x00")[0].decode("latin-1").strip()
        program, bank, bag_start = struct.unpack_from("<HHH", current, 20)
        bag_end = struct.unpack_from("<H", following, 24)[0]
        presets.append(Sf2PresetHeader(name, program, bank, bag_start, bag_end))

    samples: list[Sf2SampleHeader] = []
    for record in records(b"shdr", 46):
        name = record[:20].split(b"\x00")[0].decode("latin-1").strip()
        start, end, start_loop, end_loop, rate = struct.unpack_from("<IIIII", record, 20)
        original_pitch = record[40]
        pitch_correction = struct.unpack_from("<b", record, 41)[0]
        sample_type = struct.unpack_from("<H", record, 44)[0]
        samples.append(
            Sf2SampleHeader(
                name,
                start,
                end,
                start_loop,
                end_loop,
                rate,
                original_pitch,
                pitch_correction,
                sample_type,
            )
        )

    instruments = [
        (
            record[:20].split(b"\x00")[0].decode("latin-1").strip(),
            struct.unpack_from("<H", record, 20)[0],
        )
        for record in records(b"inst", 22)
    ]

    pair = "<HH"
    pbags = [struct.unpack(pair, r) for r in records(b"pbag", 4)]
    pgens = [struct.unpack(pair, r) for r in records(b"pgen", 4)]
    ibags = [struct.unpack(pair, r) for r in records(b"ibag", 4)]
    igens = [struct.unpack(pair, r) for r in records(b"igen", 4)]

    return Sf2Soundfont(
        presets=presets[:-1],  # dernier enregistrement = sentinelle EOP
        samples=samples[:-1],  # sentinelle EOS
        _path=path,
        _smpl_offset=smpl_offset,
        _pbags=pbags,
        _pgens=pgens,
        _instruments=instruments,
        _ibags=ibags,
        _igens=igens,
    )


def _range_of(amount: int | None, default_lo: int, default_hi: int) -> tuple[int, int]:
    if amount is None:
        return default_lo, default_hi
    lo, hi = amount & 0xFF, (amount >> 8) & 0xFF
    return (lo, hi) if lo <= hi else (hi, lo)


def _signed(amount: int) -> int:
    return int(struct.unpack("<h", struct.pack("<H", amount & 0xFFFF))[0])
