/**
 * Contrats Orphée côté TypeScript.
 *
 * Le répertoire `gen/` est produit par `contracts/generate.py` (flatc épinglé)
 * et n'est jamais commité. Les re-exports ci-dessous passent par les fichiers
 * par classe (`gen/orphee/*`) — le barrel `gen/orphee.ts` généré par flatc est
 * écrasé par chaque schéma et ne contient que le dernier.
 *
 * `scoreToCanonical` fournit la représentation canonique d'un score —
 * structure pivot commune aux lecteurs C, Python et TS (job CI `m0-roundtrip`).
 */

// score.fbs
export { Articulation } from "./gen/orphee/articulation.js";
export { ChordEvent } from "./gen/orphee/chord-event.js";
export { ChordQuality } from "./gen/orphee/chord-quality.js";
export { ControlKind } from "./gen/orphee/control-kind.js";
export { ControlPoint } from "./gen/orphee/control-point.js";
export { InstrumentRef } from "./gen/orphee/instrument-ref.js";
export { KeyMode } from "./gen/orphee/key-mode.js";
export { KeyPoint } from "./gen/orphee/key-point.js";
export { Marker } from "./gen/orphee/marker.js";
export { ModuleVersion } from "./gen/orphee/module-version.js";
export { Note } from "./gen/orphee/note.js";
export { Provenance } from "./gen/orphee/provenance.js";
export { Score } from "./gen/orphee/score.js";
export { TempoPoint } from "./gen/orphee/tempo-point.js";
export { TimeSigPoint } from "./gen/orphee/time-sig-point.js";
export { Track } from "./gen/orphee/track.js";
export { TrackKind } from "./gen/orphee/track-kind.js";

// common.fbs / audio.fbs
export { AudioAsset } from "./gen/orphee/audio-asset.js";
export { Stem } from "./gen/orphee/stem.js";
export { StemKind } from "./gen/orphee/stem-kind.js";
export { StemSet } from "./gen/orphee/stem-set.js";

// event.fbs / job.fbs
export { Event } from "./gen/orphee/event.js";
export { Job } from "./gen/orphee/job.js";
export { JobState } from "./gen/orphee/job-state.js";
export { JobStep } from "./gen/orphee/job-step.js";

// instrument.fbs
export { EngineKind } from "./gen/orphee/engine-kind.js";
export { Envelope } from "./gen/orphee/envelope.js";
export { Instrument } from "./gen/orphee/instrument.js";
export { Layer } from "./gen/orphee/layer.js";
export { LoopMode } from "./gen/orphee/loop-mode.js";
export { Profile } from "./gen/orphee/profile.js";
export { SampleFormat } from "./gen/orphee/sample-format.js";
export { Zone } from "./gen/orphee/zone.js";

// match.fbs
export { InstrumentMatch } from "./gen/orphee/instrument-match.js";
export { InstrumentMatchSet } from "./gen/orphee/instrument-match-set.js";
export { MatchExplanation } from "./gen/orphee/match-explanation.js";

export { SCORE_FILE_IDENTIFIER, ScoreFormatError, loadScore, scoreToCanonical } from "./score.js";
export type { CanonicalScore } from "./score.js";
