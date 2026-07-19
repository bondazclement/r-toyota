/** Signalétique des stems : couleur console + glyphe + libellé français. */
import type { StemKind } from "../api/client";

export const STEM_ORDER: StemKind[] = ["drums", "bass", "vocals", "guitar", "piano", "other"];

export const STEM_LABELS: Record<StemKind, string> = {
  drums: "Batterie",
  bass: "Basse",
  vocals: "Voix",
  guitar: "Guitare",
  piano: "Piano",
  other: "Autres",
};

export const STEM_COLORS: Record<StemKind, string> = {
  drums: "var(--color-stem-drums)",
  bass: "var(--color-stem-bass)",
  vocals: "var(--color-stem-vocals)",
  guitar: "var(--color-stem-guitar)",
  piano: "var(--color-stem-piano)",
  other: "var(--color-stem-other)",
};

/** Mêmes teintes en hexadécimal : le canvas de wavesurfer ne résout ni var() ni color-mix(). */
export const STEM_HEX: Record<StemKind, string> = {
  drums: "#E0584C",
  bass: "#5B8DEF",
  vocals: "#E5A83C",
  guitar: "#58B77E",
  piano: "#9B6FE8",
  other: "#5FB6C4",
};

const GLYPHS: Record<StemKind, React.ReactNode> = {
  drums: (
    <>
      <ellipse cx="12" cy="14" rx="7" ry="3.4" />
      <path d="M5 14v4c0 1.9 3.1 3.4 7 3.4s7-1.5 7-3.4v-4" />
      <path d="M8.5 11.5 15 4.5M15.5 11.5 9 4.5" />
    </>
  ),
  bass: <path d="M3 14c2-6 4-6 6 0s4 6 6 0 4-6 6 0" />,
  vocals: (
    <>
      <rect x="9" y="3" width="6" height="11" rx="3" />
      <path d="M6 11a6 6 0 0 0 12 0M12 17v4M9 21h6" />
    </>
  ),
  guitar: (
    <>
      <path d="M14 3l7 7-4.5 1L15 15.5" />
      <path d="M13.5 9.5c-4-1.5-8.5 1-9.5 5.5-.8 3.7 1.3 6 5 5.5 4.5-.6 7-5 5.5-9.5" />
    </>
  ),
  piano: (
    <>
      <rect x="3" y="6" width="18" height="12" rx="1.5" />
      <path d="M8 6v7M12 6v7M16 6v7" />
    </>
  ),
  other: <path d="M12 3v18M5 7l14 10M19 7 5 17" />,
};

export function StemGlyph({
  kind,
  className = "h-4 w-4",
}: {
  kind: StemKind;
  className?: string;
}) {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.7"
      strokeLinecap="round"
      strokeLinejoin="round"
      className={className}
      aria-hidden
    >
      {GLYPHS[kind]}
    </svg>
  );
}

export function StemBadge({ kind, present = true }: { kind: StemKind; present?: boolean }) {
  const color = STEM_COLORS[kind];
  return (
    <span
      className="inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs"
      style={{
        color: present ? color : "var(--color-faint)",
        borderColor: present ? `color-mix(in srgb, ${color} 45%, transparent)` : "var(--color-line)",
        background: present ? `color-mix(in srgb, ${color} 10%, transparent)` : "transparent",
      }}
    >
      <StemGlyph kind={kind} className="h-3.5 w-3.5" />
      {STEM_LABELS[kind]}
      {!present && <span className="text-[0.65rem] uppercase tracking-wider">absent</span>}
    </span>
  );
}
