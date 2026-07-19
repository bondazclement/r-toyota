/**
 * Gestionnaire d'instruments (SPEC §7.4) — la lutherie d'Orphée.
 * Recherche, filtres famille/licence, pré-écoute d'une note rendue à la volée.
 */
import { useQuery } from "@tanstack/react-query";
import { useMemo, useState } from "react";

import { type Instrument, instruments } from "../api/client";
import { AppShell } from "../components/AppShell";
import { PreviewButton } from "../components/PreviewButton";
import { EmptyState, TuningSpinner } from "../components/ui";

const FAMILY_LABELS: Record<string, string> = {
  keyboard: "Claviers",
  string: "Cordes",
  ensemble: "Ensembles",
  brass: "Cuivres",
  reed: "Anches",
  pipe: "Flûtes",
  synth: "Synthés",
  world: "Monde",
  percussion: "Percussions",
  fx: "Effets",
};

export function InstrumentsPage() {
  const [family, setFamily] = useState("");
  const [q, setQ] = useState("");
  const [license, setLicense] = useState("");

  const library = useQuery({
    queryKey: ["instruments", family, q, license],
    queryFn: () => instruments.list({ family, q, license }),
  });

  const families = useMemo(() => {
    const roots = new Set((library.data ?? []).map((item) => item.family.split(".")[0]));
    return Object.keys(FAMILY_LABELS).filter((root) => family.startsWith(root) || roots.has(root));
  }, [library.data, family]);

  return (
    <AppShell>
      <header className="mb-8 flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="font-display text-3xl text-ink" style={{ fontWeight: 540 }}>
            Instruments
          </h1>
          <p className="mt-1.5 text-sm text-muted">
            La lutherie d'Orphée : bibliothèques libres importées, indexées et pré-écoutables.
          </p>
        </div>
        {library.data && (
          <span className="text-xs text-faint tabular-nums">
            {library.data.length} instruments ·{" "}
            {library.data.filter((item) => item.indexed).length} indexés
          </span>
        )}
      </header>

      <div className="mb-6 flex flex-wrap items-center gap-3">
        <input
          value={q}
          onChange={(event) => setQ(event.target.value)}
          placeholder="Rechercher un instrument…"
          aria-label="Rechercher un instrument"
          className="w-64 rounded-md border border-line bg-raised px-3 py-2 text-sm text-ink
            placeholder:text-faint focus:border-accent-dim"
        />
        <select
          value={family}
          onChange={(event) => setFamily(event.target.value)}
          aria-label="Filtrer par famille"
          className="rounded-md border border-line bg-raised px-3 py-2 text-sm text-ink
            focus:border-accent-dim"
        >
          <option value="">Toutes les familles</option>
          {families.map((root) => (
            <option key={root} value={root}>
              {FAMILY_LABELS[root] ?? root}
            </option>
          ))}
        </select>
        <input
          value={license}
          onChange={(event) => setLicense(event.target.value)}
          placeholder="Licence (MIT, CC0…)"
          aria-label="Filtrer par licence"
          className="w-40 rounded-md border border-line bg-raised px-3 py-2 text-sm text-ink
            placeholder:text-faint focus:border-accent-dim"
        />
      </div>

      {library.isPending && <TuningSpinner label="Accord de la bibliothèque…" />}
      {library.data && library.data.length === 0 && (
        <EmptyState title="Aucun instrument ne répond à ces critères.">
          L'amorçage du corpus se fait côté serveur : `app.bootstrap_instruments --index`.
        </EmptyState>
      )}

      {library.data && library.data.length > 0 && (
        <ul className="divide-y divide-line rounded-xl border border-line bg-surface">
          {library.data.map((item) => (
            <InstrumentRow key={item.id} item={item} />
          ))}
        </ul>
      )}
    </AppShell>
  );
}

function InstrumentRow({ item }: { item: Instrument }) {
  return (
    <li className="flex items-center gap-4 px-4 py-3">
      <PreviewButton url={item.preview_url} label={`Écouter ${item.name}`} />
      <div className="min-w-0 flex-1">
        <p className="truncate text-sm text-ink">{item.name}</p>
        <p className="mt-0.5 flex flex-wrap gap-x-3 text-xs text-faint">
          <span className="text-muted">{item.family}</span>
          <span>{item.library}</span>
        </p>
      </div>
      <span
        className="hidden rounded border border-line px-1.5 py-0.5 text-[0.65rem] uppercase
          tracking-wider text-muted sm:block"
        title="Licence vérifiée et stockée (SPEC §12)"
      >
        {item.license}
      </span>
      <span
        className={`h-2 w-2 rounded-full ${item.indexed ? "bg-ok" : "bg-faint"}`}
        title={item.indexed ? "Empreintes indexées" : "Non indexé"}
        aria-label={item.indexed ? "indexé" : "non indexé"}
      />
    </li>
  );
}
