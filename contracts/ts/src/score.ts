/**
 * Lecture d'un `.orph` et conversion en représentation canonique — miroir
 * exact de `orphee_contracts.score_to_canonical` (Python). Les deux lecteurs
 * doivent produire la même structure sur un même binaire (critère M0).
 */

import * as flatbuffers from "flatbuffers";

import { Score } from "./gen/orphee/score.js";

export const SCORE_FILE_IDENTIFIER = "ORPH";

export interface CanonicalScore {
  format_version: number;
  ppq: number;
  title?: string;
  tempo: { tick: number; micros_per_quarter: number }[];
  time_signature: { tick: number; numerator: number; denominator: number }[];
  key: { tick: number; tonic: number; mode: number }[];
  tracks: {
    id: number;
    name?: string;
    kind: number;
    instrument?: { id?: string; program: number; bank: number };
    notes: {
      tick: number;
      duration: number;
      pitch: number;
      velocity: number;
      channel: number;
      articulation: number;
      raw_onset_us: number;
      confidence: number;
    }[];
    controls: { tick: number; kind: number; number: number; value: number }[];
  }[];
  chords: {
    tick: number;
    duration: number;
    root: number;
    quality: number;
    bass: number;
    confidence: number;
  }[];
  markers: { tick: number; label?: string }[];
  provenance?: {
    generator?: string;
    generator_version?: string;
    source_hash?: string;
    created_unix: number;
    modules: { name?: string; version?: string }[];
  };
}

export class ScoreFormatError extends Error {}

export function loadScore(buffer: Uint8Array): Score {
  const buf = new flatbuffers.ByteBuffer(buffer);
  const identifier = new TextDecoder().decode(buffer.subarray(4, 8));
  if (buffer.length < 8 || identifier !== SCORE_FILE_IDENTIFIER) {
    throw new ScoreFormatError("identifiant de fichier 'ORPH' absent");
  }
  return Score.getRootAsScore(buf);
}

function setIf<T extends object, K extends keyof T>(
  target: T,
  key: K,
  value: T[K] | null,
): void {
  if (value !== null) {
    target[key] = value;
  }
}

export function scoreToCanonical(buffer: Uint8Array): CanonicalScore {
  const score = loadScore(buffer);

  const out: CanonicalScore = {
    format_version: score.formatVersion(),
    ppq: score.ppq(),
    tempo: [],
    time_signature: [],
    key: [],
    tracks: [],
    chords: [],
    markers: [],
  };
  setIf(out, "title", score.title());

  for (let i = 0; i < score.tempoMapLength(); i++) {
    const point = score.tempoMap(i)!;
    out.tempo.push({
      tick: point.tick(),
      micros_per_quarter: point.microsPerQuarter(),
    });
  }
  for (let i = 0; i < score.timeSigMapLength(); i++) {
    const point = score.timeSigMap(i)!;
    out.time_signature.push({
      tick: point.tick(),
      numerator: point.numerator(),
      denominator: point.denominator(),
    });
  }
  for (let i = 0; i < score.keyMapLength(); i++) {
    const point = score.keyMap(i)!;
    out.key.push({ tick: point.tick(), tonic: point.tonic(), mode: point.mode() });
  }

  for (let ti = 0; ti < score.tracksLength(); ti++) {
    const track = score.tracks(ti)!;
    const entry: CanonicalScore["tracks"][number] = {
      id: track.id(),
      kind: track.kind(),
      notes: [],
      controls: [],
    };
    setIf(entry, "name", track.name());
    // L'ordre des clés suit le lecteur Python : name avant kind.
    const instrument = track.instrumentBinding();
    if (instrument !== null) {
      const inst: NonNullable<CanonicalScore["tracks"][number]["instrument"]> = {
        program: instrument.program(),
        bank: instrument.bank(),
      };
      setIf(inst, "id", instrument.id());
      entry.instrument = inst;
    }
    for (let i = 0; i < track.notesLength(); i++) {
      const note = track.notes(i)!;
      entry.notes.push({
        tick: note.tick(),
        duration: note.duration(),
        pitch: note.pitch(),
        velocity: note.velocity(),
        channel: note.channel(),
        articulation: note.articulation(),
        raw_onset_us: note.rawOnsetUs(),
        confidence: note.confidence(),
      });
    }
    for (let i = 0; i < track.controlsLength(); i++) {
      const control = track.controls(i)!;
      entry.controls.push({
        tick: control.tick(),
        kind: control.kind(),
        number: control.number(),
        value: control.value(),
      });
    }
    out.tracks.push(entry);
  }

  for (let i = 0; i < score.chordsLength(); i++) {
    const chord = score.chords(i)!;
    out.chords.push({
      tick: chord.tick(),
      duration: chord.duration(),
      root: chord.root(),
      quality: chord.quality(),
      bass: chord.bass(),
      confidence: chord.confidence(),
    });
  }

  for (let i = 0; i < score.markersLength(); i++) {
    const marker = score.markers(i)!;
    const entry: CanonicalScore["markers"][number] = { tick: marker.tick() };
    setIf(entry, "label", marker.label());
    out.markers.push(entry);
  }

  const provenance = score.provenance();
  if (provenance !== null) {
    const createdUnix = provenance.createdUnix();
    // orph-compile borne created_unix à 2^53-1 ; un binaire au-delà ne peut
    // pas être représenté exactement en JS — erreur franche plutôt qu'une
    // divergence silencieuse avec le lecteur Python.
    if (createdUnix > BigInt(Number.MAX_SAFE_INTEGER)) {
      throw new ScoreFormatError("provenance.created_unix dépasse 2^53-1");
    }
    const prov: NonNullable<CanonicalScore["provenance"]> = {
      created_unix: Number(createdUnix),
      modules: [],
    };
    setIf(prov, "generator", provenance.generator());
    setIf(prov, "generator_version", provenance.generatorVersion());
    setIf(prov, "source_hash", provenance.sourceHash());
    for (let i = 0; i < provenance.modulesLength(); i++) {
      const module = provenance.modules(i)!;
      const entry: NonNullable<CanonicalScore["provenance"]>["modules"][number] = {};
      setIf(entry, "name", module.name());
      setIf(entry, "version", module.version());
      prov.modules.push(entry);
    }
    out.provenance = prov;
  }

  return out;
}
