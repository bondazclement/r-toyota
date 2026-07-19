/** La lyre d'Orphée — marque du projet. Monochrome (currentColor), lisible à 20 px. */
export function Lyre({ className = "h-8 w-8" }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 64 64"
      fill="none"
      stroke="currentColor"
      className={className}
      role="img"
      aria-label="Lyre d'Orphée"
    >
      <path
        d="M18 6 C9 17 8.5 31 15 40.5 C19 46 25 50 32 51"
        strokeWidth="3.6"
        strokeLinecap="round"
      />
      <path
        d="M46 6 C55 17 55.5 31 49 40.5 C45 46 39 50 32 51"
        strokeWidth="3.6"
        strokeLinecap="round"
      />
      <line x1="17" y1="16.5" x2="47" y2="16.5" strokeWidth="3.4" strokeLinecap="round" />
      <line x1="24.5" y1="16.5" x2="27" y2="47.5" strokeWidth="1.6" />
      <line x1="32" y1="16.5" x2="32" y2="48.5" strokeWidth="1.6" />
      <line x1="39.5" y1="16.5" x2="37" y2="47.5" strokeWidth="1.6" />
      <line x1="32" y1="51" x2="32" y2="56.5" strokeWidth="3" />
      <line x1="25" y1="57.5" x2="39" y2="57.5" strokeWidth="3.4" strokeLinecap="round" />
    </svg>
  );
}

export function Wordmark({ compact = false }: { compact?: boolean }) {
  return (
    <span className="inline-flex items-baseline gap-2 select-none">
      <span
        className="font-display text-accent"
        style={{ fontWeight: 560, fontVariationSettings: '"opsz" 40' }}
      >
        <span className={compact ? "text-xl" : "text-2xl"}>Orphée</span>
      </span>
      {!compact && (
        <span className="text-[0.65rem] uppercase tracking-[0.28em] text-faint">
          suite musicale
        </span>
      )}
    </span>
  );
}
