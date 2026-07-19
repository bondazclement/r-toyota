/**
 * Grille d'accords lettrée (SPEC §4.4) — affichage et corrections.
 *
 * Chaque accord est une « case » de grille, comme sur une feuille de bœuf :
 * position mesure.temps (4/4, PPQ 960), symbole en grand (Em, G/B, Cmaj7),
 * confiance en liseré. Cliquer une case ouvre l'éditeur (fondamentale,
 * qualité, basse) ; « Enregistrer » refabrique les quatre formats côté
 * serveur (PATCH /tracks/{id}/chords) sans perdre les timings bruts.
 */
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";

import {
  CHORD_QUALITIES,
  type Chord,
  type ChordQuality,
  type KeyInfo,
  tracks,
} from "../api/client";
import { Button } from "./ui";

const PPQ = 960;
const TICKS_PER_MEASURE = 4 * PPQ; // 4/4

export const PITCH_CLASSES = [
  "C",
  "C#",
  "D",
  "D#",
  "E",
  "F",
  "F#",
  "G",
  "G#",
  "A",
  "A#",
  "B",
] as const;

const QUALITY_LABELS: Record<ChordQuality, string> = {
  N: "N.C. (silence)",
  maj: "majeur",
  min: "mineur",
  dim: "diminué",
  aug: "augmenté",
  sus2: "sus2",
  sus4: "sus4",
  "7": "7 (dominante)",
  maj7: "maj7",
  min7: "m7",
  min7b5: "m7♭5",
  "6": "6",
  min6: "m6",
  add9: "add9",
};

function positionOf(tick: number): string {
  const measure = Math.floor(tick / TICKS_PER_MEASURE) + 1;
  const beat = Math.floor((tick % TICKS_PER_MEASURE) / PPQ) + 1;
  return beat === 1 ? `${measure}` : `${measure}.${beat}`;
}

export function ChordGrid({
  trackId,
  musicKey,
  chords,
}: {
  trackId: string;
  musicKey: KeyInfo | null;
  chords: Chord[];
}) {
  const queryClient = useQueryClient();
  const [draft, setDraft] = useState<Chord[]>(chords);
  const [selected, setSelected] = useState<number | null>(null);

  // Re-synchronise le brouillon quand le serveur renvoie une nouvelle grille.
  useEffect(() => {
    setDraft(chords);
    setSelected(null);
  }, [chords]);

  const dirty = draft !== chords;

  const save = useMutation({
    mutationFn: () =>
      tracks.updateChords(
        trackId,
        draft.map((chord) => ({
          start_tick: chord.start_tick,
          end_tick: chord.end_tick,
          root: chord.root,
          quality: chord.quality,
          bass: chord.bass,
          confidence: chord.confidence,
        })),
      ),
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["chords", trackId] }),
        queryClient.invalidateQueries({ queryKey: ["track", trackId] }),
      ]);
    },
  });

  const edit = (index: number, patch: Partial<Chord>) => {
    setDraft((current) =>
      current.map((chord, i) => (i === index ? { ...chord, ...patch, label: "" } : chord)),
    );
  };

  if (chords.length === 0) {
    return (
      <p className="text-sm text-faint">
        Aucun accord détecté sur ce morceau (signal trop court ou non harmonique).
      </p>
    );
  }

  return (
    <div>
      {musicKey && (
        <p className="mb-3 flex items-center gap-2 text-sm text-muted">
          <span className="font-display text-accent" aria-hidden>
            ♮
          </span>
          Tonalité estimée : <strong className="font-medium text-ink">{musicKey.label}</strong>
          <ConfidenceMeter value={musicKey.confidence} />
        </p>
      )}

      <ol className="flex flex-wrap gap-2" aria-label="Grille d'accords">
        {draft.map((chord, index) => (
          <li key={`${chord.start_tick}`}>
            <button
              type="button"
              onClick={() => setSelected((current) => (current === index ? null : index))}
              aria-pressed={selected === index}
              className={`min-w-16 rounded-lg border px-3 py-2 text-left transition-colors ${
                selected === index
                  ? "border-accent bg-raised"
                  : "border-line bg-surface hover:border-accent-dim"
              }`}
            >
              <span className="block text-[0.65rem] text-faint tabular-nums">
                {positionOf(chord.start_tick)}
              </span>
              <span className="block font-display text-lg text-ink" style={{ fontWeight: 540 }}>
                {labelOf(chord)}
              </span>
              <span
                className="mt-1 block h-0.5 rounded-full bg-accent"
                style={{ width: `${Math.round(20 + chord.confidence * 80)}%`, opacity: 0.7 }}
                title={`confiance ${(chord.confidence * 100).toFixed(0)} %`}
                aria-hidden
              />
            </button>
          </li>
        ))}
      </ol>

      {selected !== null && draft[selected] && (
        <ChordEditor
          chord={draft[selected]}
          onChange={(patch) => edit(selected, patch)}
          onClose={() => setSelected(null)}
        />
      )}

      {(dirty || save.isPending) && (
        <div className="mt-4 flex items-center gap-3">
          <Button onClick={() => save.mutate()} disabled={save.isPending}>
            {save.isPending ? "Regravure…" : "Enregistrer la grille"}
          </Button>
          <Button
            variant="ghost"
            disabled={save.isPending}
            onClick={() => {
              setDraft(chords);
              setSelected(null);
            }}
          >
            Annuler les corrections
          </Button>
          {save.isError && (
            <span className="text-sm text-danger">
              {save.error instanceof Error ? save.error.message : "Échec de l'enregistrement"}
            </span>
          )}
        </div>
      )}
    </div>
  );
}

/** Symbole lettré recalculé localement pour l'aperçu des corrections. */
function labelOf(chord: Chord): string {
  if (chord.label && chord.quality !== "N") return chord.label || "N.C.";
  if (chord.quality === "N") return "N.C.";
  const suffix: Partial<Record<ChordQuality, string>> = {
    maj: "",
    min: "m",
    min7: "m7",
    min6: "m6",
    min7b5: "m7b5",
  };
  let name = `${PITCH_CLASSES[chord.root]}${suffix[chord.quality] ?? chord.quality}`;
  if (chord.bass !== null && chord.bass !== chord.root) {
    name += `/${PITCH_CLASSES[chord.bass]}`;
  }
  return name;
}

function ChordEditor({
  chord,
  onChange,
  onClose,
}: {
  chord: Chord;
  onChange: (patch: Partial<Chord>) => void;
  onClose: () => void;
}) {
  return (
    <div className="mt-4 flex flex-wrap items-end gap-3 rounded-lg border border-line bg-raised px-4 py-3">
      <EditorSelect
        id="chord-root"
        label="Fondamentale"
        value={String(chord.root)}
        onChange={(value) => onChange({ root: Number(value) })}
        options={PITCH_CLASSES.map((name, i) => [String(i), name])}
      />
      <EditorSelect
        id="chord-quality"
        label="Qualité"
        value={chord.quality}
        onChange={(value) => onChange({ quality: value as ChordQuality })}
        options={CHORD_QUALITIES.map((quality) => [quality, QUALITY_LABELS[quality]])}
      />
      <EditorSelect
        id="chord-bass"
        label="Basse (inversion)"
        value={chord.bass === null ? "" : String(chord.bass)}
        onChange={(value) => onChange({ bass: value === "" ? null : Number(value) })}
        options={[["", "—"], ...PITCH_CLASSES.map((name, i) => [String(i), name] as const)]}
      />
      <Button variant="ghost" onClick={onClose}>
        Fermer
      </Button>
    </div>
  );
}

function EditorSelect({
  id,
  label,
  value,
  onChange,
  options,
}: {
  id: string;
  label: string;
  value: string;
  onChange: (value: string) => void;
  options: ReadonlyArray<readonly [string, string]>;
}) {
  return (
    <label htmlFor={id} className="text-[0.8rem] font-medium text-muted">
      <span className="mb-1.5 block">{label}</span>
      <select
        id={id}
        value={value}
        onChange={(event) => onChange(event.target.value)}
        className="rounded-md border border-line bg-surface px-3 py-2 text-sm text-ink
          focus:border-accent-dim"
      >
        {options.map(([optionValue, optionLabel]) => (
          <option key={optionValue} value={optionValue}>
            {optionLabel}
          </option>
        ))}
      </select>
    </label>
  );
}

function ConfidenceMeter({ value }: { value: number }) {
  return (
    <span
      className="inline-block h-1 w-12 overflow-hidden rounded-full bg-overlay align-middle"
      title={`confiance ${(value * 100).toFixed(0)} %`}
    >
      <span
        className="block h-full rounded-full bg-accent"
        style={{ width: `${Math.round(value * 100)}%` }}
      />
    </span>
  );
}
