/** Lecteur de stem : forme d'onde wavesurfer + transport, couleur console. */
import { useEffect, useRef, useState } from "react";
import WaveSurfer from "wavesurfer.js";

import type { Stem } from "../api/client";
import { STEM_COLORS, STEM_HEX, STEM_LABELS, StemGlyph } from "./stems";

export function StemPlayer({
  stem,
  muted,
  onToggleMute,
  solo,
  onToggleSolo,
}: {
  stem: Stem;
  muted: boolean;
  onToggleMute: () => void;
  solo: boolean;
  onToggleSolo: () => void;
}) {
  const containerRef = useRef<HTMLDivElement>(null);
  const surferRef = useRef<WaveSurfer | null>(null);
  const [playing, setPlaying] = useState(false);
  const [ready, setReady] = useState(false);
  const color = STEM_COLORS[stem.kind];

  useEffect(() => {
    if (!containerRef.current) return;
    const surfer = WaveSurfer.create({
      container: containerRef.current,
      url: stem.url,
      height: 52,
      normalize: true,
      barWidth: 2,
      barGap: 1,
      barRadius: 2,
      waveColor: `${STEM_HEX[stem.kind]}66`,
      progressColor: STEM_HEX[stem.kind],
      cursorColor: "#F0E9DB",
      cursorWidth: 1,
    });
    surferRef.current = surfer;
    surfer.on("ready", () => setReady(true));
    surfer.on("play", () => setPlaying(true));
    surfer.on("pause", () => setPlaying(false));
    surfer.on("finish", () => setPlaying(false));
    return () => {
      surfer.destroy();
      surferRef.current = null;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [stem.url]);

  useEffect(() => {
    surferRef.current?.setMuted(muted);
  }, [muted]);

  return (
    <div
      className="stem-wave rounded-lg border bg-raised px-4 py-3"
      style={{ borderColor: `color-mix(in srgb, ${color} 25%, var(--color-line))` }}
    >
      <div className="mb-2 flex items-center justify-between">
        <span className="flex items-center gap-2 text-sm" style={{ color }}>
          <StemGlyph kind={stem.kind} />
          <span className="font-medium">{STEM_LABELS[stem.kind]}</span>
          <span className="text-xs text-faint tabular-nums">
            {(stem.rms_centi_dbfs / 100).toFixed(1)} dB
          </span>
        </span>
        <span className="flex items-center gap-1.5">
          <TransportButton
            label={playing ? "Pause" : "Lecture"}
            onClick={() => void surferRef.current?.playPause()}
            disabled={!ready}
            active={playing}
          >
            {playing ? (
              <path d="M9 6v12M15 6v12" />
            ) : (
              <path d="M8 5.5v13l11-6.5z" fill="currentColor" stroke="none" />
            )}
          </TransportButton>
          <ConsoleKey label="Solo" active={solo} onClick={onToggleSolo}>
            S
          </ConsoleKey>
          <ConsoleKey label="Muet" active={muted} onClick={onToggleMute}>
            M
          </ConsoleKey>
        </span>
      </div>
      <div ref={containerRef} aria-label={`Forme d'onde — ${STEM_LABELS[stem.kind]}`} />
    </div>
  );
}

function TransportButton({
  children,
  label,
  onClick,
  disabled,
  active,
}: {
  children: React.ReactNode;
  label: string;
  onClick: () => void;
  disabled?: boolean;
  active?: boolean;
}) {
  return (
    <button
      type="button"
      aria-label={label}
      title={label}
      onClick={onClick}
      disabled={disabled}
      className={`flex h-8 w-8 items-center justify-center rounded-full border transition-colors
        ${active ? "border-accent text-accent" : "border-line text-muted hover:text-ink"}
        disabled:opacity-40`}
    >
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="h-4 w-4">
        {children}
      </svg>
    </button>
  );
}

function ConsoleKey({
  children,
  label,
  active,
  onClick,
}: {
  children: React.ReactNode;
  label: string;
  active: boolean;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      aria-label={label}
      aria-pressed={active}
      title={label}
      onClick={onClick}
      className={`h-8 w-8 rounded-md border text-xs font-semibold transition-colors
        ${
          active
            ? "border-accent bg-accent text-bg"
            : "border-line text-muted hover:border-line-strong hover:text-ink"
        }`}
    >
      {children}
    </button>
  );
}
