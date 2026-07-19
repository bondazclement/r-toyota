/**
 * Round-trip TS des contrats `.orph` (critère de sortie M0) : les binaires
 * commités de contracts/fixtures sont lus et comparés aux goldens canoniques
 * partagés avec le lecteur Python.
 */

import { readFileSync } from "node:fs";
import { join } from "node:path";

import { describe, expect, it } from "vitest";

import { ScoreFormatError, scoreToCanonical } from "../src/score.js";

const FIXTURES = join(__dirname, "..", "..", "fixtures");

function loadFixture(name: string): Uint8Array {
  return new Uint8Array(readFileSync(join(FIXTURES, `${name}.orph`)));
}

function loadGolden(name: string): unknown {
  return JSON.parse(readFileSync(join(FIXTURES, `${name}.expected.json`), "utf-8"));
}

describe("scoreToCanonical", () => {
  it.each(["minimal", "full"])("correspond au golden %s", (name) => {
    expect(scoreToCanonical(loadFixture(name))).toEqual(loadGolden(name));
  });

  it("vérifie des invariants métier de la fixture complète", () => {
    const canonical = scoreToCanonical(loadFixture("full"));
    expect(canonical.ppq).toBe(960);
    // bpm = 120.0 converti en 500000 µs/noire.
    expect(canonical.tempo[2]!.micros_per_quarter).toBe(500000);
    // G/B : root 7, bass 11 ; accord N : bass 255.
    expect(canonical.chords[1]).toMatchObject({ root: 7, bass: 11 });
    expect(canonical.chords[3]!.bass).toBe(255);
    // Timing brut pré-quantification préservé (SPEC §4.7).
    expect(canonical.tracks[0]!.notes[2]!.raw_onset_us).toBe(1013700);
  });

  it("rejette un identifiant de fichier invalide", () => {
    expect(() => scoreToCanonical(new Uint8Array([0, 0, 0, 0, 88, 88, 88, 88, 1]))).toThrow(
      ScoreFormatError,
    );
  });
});
