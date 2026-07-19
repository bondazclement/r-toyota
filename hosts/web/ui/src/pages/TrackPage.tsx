import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useParams } from "react-router-dom";

import { type StemKind, tracks } from "../api/client";
import { AppShell } from "../components/AppShell";
import { ChordGrid } from "../components/ChordGrid";
import { MatchesPanel } from "../components/MatchesPanel";
import { EngravedScore } from "../components/EngravedScore";
import { PipelineProgress } from "../components/PipelineProgress";
import { StemPlayer } from "../components/StemPlayer";
import { StemBadge } from "../components/stems";
import { Button, SectionTitle, TuningSpinner } from "../components/ui";

export function TrackPage() {
  const { trackId = "" } = useParams();
  const detail = useQuery({
    queryKey: ["track", trackId],
    queryFn: () => tracks.detail(trackId),
    // Sondage rapide tant que l'analyse tourne, puis au repos.
    refetchInterval: (query) => {
      const state = query.state.data?.job?.state;
      return state === "pending" || state === "running" ? 800 : false;
    },
  });

  const [soloed, setSoloed] = useState<StemKind | null>(null);
  const [mutedKinds, setMutedKinds] = useState<Set<StemKind>>(new Set());
  const [engraved, setEngraved] = useState(false);

  const hasScore = Boolean(detail.data?.score);
  const grid = useQuery({
    queryKey: ["chords", trackId],
    queryFn: () => tracks.chords(trackId),
    enabled: hasScore,
  });

  if (detail.isPending) {
    return (
      <AppShell>
        <TuningSpinner label="Chargement du morceau…" />
      </AppShell>
    );
  }
  if (detail.error || !detail.data) {
    return (
      <AppShell>
        <p className="text-sm text-danger">Morceau introuvable.</p>
      </AppShell>
    );
  }

  const track = detail.data;
  const running = track.job && (track.job.state === "running" || track.job.state === "pending");
  const presentStems = track.stems.filter((stem) => stem.present);
  const absentStems = track.stems.filter((stem) => !stem.present);

  const isMuted = (kind: StemKind) =>
    soloed !== null ? kind !== soloed : mutedKinds.has(kind);

  return (
    <AppShell>
      <nav className="mb-6 text-sm text-muted">
        <Link to="/projects" className="hover:text-ink">
          Projets
        </Link>{" "}
        <span className="text-faint">/</span>{" "}
        <Link to={`/projects/${track.project_id}`} className="hover:text-ink">
          Morceaux
        </Link>{" "}
        <span className="text-faint">/</span>{" "}
        <span className="text-ink">{track.title || track.original_filename}</span>
      </nav>

      <header className="mb-8">
        <h1 className="font-display text-3xl text-ink" style={{ fontWeight: 540 }}>
          {track.asset?.title || track.title || track.original_filename}
        </h1>
        <p className="mt-1.5 flex flex-wrap gap-x-4 gap-y-1 text-sm text-muted">
          {track.asset?.artist && <span>{track.asset.artist}</span>}
          {track.asset && (
            <>
              <span className="tabular-nums">
                {formatDuration(track.asset.duration_us)} · {track.asset.codec.toUpperCase()} ·{" "}
                {track.asset.channels === 2 ? "stéréo" : "mono"}
              </span>
              {track.asset.lufs_centi !== null && (
                <span className="tabular-nums">{(track.asset.lufs_centi / 100).toFixed(1)} LUFS</span>
              )}
            </>
          )}
        </p>
      </header>

      {track.job && (running || track.job.state === "failed") && (
        <section className="mb-10">
          <div className="mb-3">
            <SectionTitle>{running ? "Analyse en cours" : "Analyse"}</SectionTitle>
          </div>
          <PipelineProgress job={track.job} />
        </section>
      )}

      {track.score && (
        <section className="mb-10">
          <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
            <SectionTitle>Partition</SectionTitle>
            <span className="text-xs text-faint tabular-nums">
              {Math.round(track.score.tempo_bpm)} BPM · {track.score.note_count} notes · PPQ 960
            </span>
          </div>
          <div className="flex flex-wrap gap-2">
            {(
              [
                ["orph", ".orph", "Format natif Orphée"],
                ["musicxml", "MusicXML", "Partition (MuseScore, Finale…)"],
                ["midi", "MIDI", "Séquenceurs & DAW"],
              ] as const
            ).map(([key, label, title]) => (
              <a
                key={key}
                href={track.score!.urls[key]}
                download
                title={title}
                className="rounded-md border border-line px-3 py-2 text-sm text-muted
                  transition-colors hover:border-accent-dim hover:text-ink"
              >
                ↓ {label}
              </a>
            ))}
          </div>
        </section>
      )}

      {track.score && (
        <section className="mb-10">
          <div className="mb-4">
            <SectionTitle>Grille d'accords</SectionTitle>
          </div>
          {grid.isPending && <TuningSpinner label="Lecture de la grille…" />}
          {grid.data && (
            <ChordGrid trackId={trackId} musicKey={grid.data.key} chords={grid.data.chords} />
          )}
        </section>
      )}

      {track.score && (
        <section className="mb-10">
          <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
            <SectionTitle>Partition gravée</SectionTitle>
            {!engraved && (
              <Button variant="ghost" onClick={() => setEngraved(true)}>
                Graver la partition
              </Button>
            )}
          </div>
          {engraved ? (
            <EngravedScore musicxmlUrl={track.score.urls.musicxml} />
          ) : (
            <p className="text-xs text-faint">
              Gravure Verovio dans le navigateur — le moteur (~7 Mo) n'est chargé qu'à la
              demande.
            </p>
          )}
        </section>
      )}

      {presentStems.length > 0 && (
        <section>
          <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
            <SectionTitle>Pistes séparées</SectionTitle>
            <span className="text-xs text-faint">
              {track.stems[0]?.separator} — S : solo, M : muet
            </span>
          </div>
          <div className="space-y-3">
            {presentStems.map((stem) => (
              <StemPlayer
                key={stem.kind}
                stem={stem}
                muted={isMuted(stem.kind)}
                onToggleMute={() =>
                  setMutedKinds((previous) => {
                    const next = new Set(previous);
                    if (next.has(stem.kind)) next.delete(stem.kind);
                    else next.add(stem.kind);
                    return next;
                  })
                }
                solo={soloed === stem.kind}
                onToggleSolo={() =>
                  setSoloed((current) => (current === stem.kind ? null : stem.kind))
                }
              />
            ))}
          </div>
          {absentStems.length > 0 && (
            <p className="mt-5 flex flex-wrap items-center gap-2 text-xs text-faint">
              Non détectés dans ce morceau :
              {absentStems.map((stem) => (
                <StemBadge key={stem.kind} kind={stem.kind} present={false} />
              ))}
            </p>
          )}
        </section>
      )}

      {presentStems.length > 0 && track.status === "ready" && (
        <section className="mt-10">
          <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
            <SectionTitle>Instruments suggérés</SectionTitle>
            <Link to="/instruments" className="text-xs text-muted hover:text-ink">
              Ouvrir la bibliothèque →
            </Link>
          </div>
          <MatchesPanel trackId={trackId} enabled />
        </section>
      )}
    </AppShell>
  );
}

function formatDuration(durationUs: number): string {
  const total = Math.round(durationUs / 1_000_000);
  const minutes = Math.floor(total / 60);
  const seconds = total % 60;
  return `${minutes}:${String(seconds).padStart(2, "0")}`;
}
