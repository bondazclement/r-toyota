/**
 * Appariements d'instruments par piste (SPEC §4.8) — top-10 justifié.
 * Chaque suggestion est pré-écoutable (note rendue dans la tessiture de la
 * piste) pour comparer à l'oreille avec le stem au-dessus.
 */
import { useQuery } from "@tanstack/react-query";

import { type InstrumentMatch, type StemMatches, matches } from "../api/client";
import { PreviewButton } from "./PreviewButton";
import { STEM_COLORS, STEM_LABELS, StemGlyph } from "./stems";
import { TuningSpinner } from "./ui";

export function MatchesPanel({ trackId, enabled }: { trackId: string; enabled: boolean }) {
  const query = useQuery({
    queryKey: ["matches", trackId],
    queryFn: () => matches.ofTrack(trackId),
    enabled,
    staleTime: 5 * 60_000, // le calcul des empreintes de stems n'est pas gratuit
    retry: false,
  });

  if (!enabled) return null;
  if (query.isPending) {
    return <TuningSpinner label="Écoute des timbres (empreintes + k-NN pgvector)…" />;
  }
  if (query.error) {
    return (
      <p className="text-sm text-faint">
        Appariement indisponible :{" "}
        {query.error instanceof Error ? query.error.message : "erreur"} — la bibliothèque
        doit être indexée (`app.bootstrap_instruments --index`).
      </p>
    );
  }
  const stems = (query.data ?? []).filter((entry) => entry.matches.length > 0);
  if (stems.length === 0) {
    return <p className="text-sm text-faint">Aucun appariement (bibliothèque vide ?).</p>;
  }
  return (
    <div className="space-y-6">
      {stems.map((entry) => (
        <StemMatchesCard key={entry.stem} entry={entry} />
      ))}
    </div>
  );
}

function StemMatchesCard({ entry }: { entry: StemMatches }) {
  const color = STEM_COLORS[entry.stem];
  return (
    <section
      className="rounded-xl border bg-surface"
      style={{ borderColor: `color-mix(in srgb, ${color} 30%, var(--color-line))` }}
    >
      <header className="flex items-center gap-2 border-b border-line px-4 py-2.5" style={{ color }}>
        <StemGlyph kind={entry.stem} className="h-4 w-4" />
        <span className="text-sm font-medium">{STEM_LABELS[entry.stem]}</span>
        <span className="ml-auto text-[0.65rem] uppercase tracking-wider text-faint">
          top {entry.matches.length}
        </span>
      </header>
      <ol className="divide-y divide-line">
        {entry.matches.map((match, index) => (
          <MatchRow key={match.instrument_id} match={match} rank={index + 1} />
        ))}
      </ol>
    </section>
  );
}

function MatchRow({ match, rank }: { match: InstrumentMatch; rank: number }) {
  return (
    <li className="flex items-start gap-3 px-4 py-2.5">
      <span className="mt-1 w-5 shrink-0 text-right text-xs text-faint tabular-nums">{rank}</span>
      <PreviewButton url={match.preview_url} label={`Écouter ${match.name}`} />
      <div className="min-w-0 flex-1">
        <p className="flex flex-wrap items-baseline gap-x-2 text-sm text-ink">
          {match.name}
          <span className="text-xs text-faint">
            {match.library} · {match.family}
          </span>
        </p>
        {match.explanation.length > 0 && (
          <p className="mt-1 text-xs leading-relaxed text-muted">
            {match.explanation.join(" · ")}
          </p>
        )}
      </div>
      <div className="mt-1 w-24 shrink-0">
        <div className="flex items-baseline justify-between text-xs">
          <span className="text-faint">score</span>
          <span className="text-ink tabular-nums">{match.score.toFixed(2)}</span>
        </div>
        <div className="mt-1 h-1 overflow-hidden rounded-full bg-overlay">
          <div
            className="h-full rounded-full bg-accent"
            style={{ width: `${Math.round(Math.min(1, match.score) * 100)}%` }}
          />
        </div>
      </div>
    </li>
  );
}
