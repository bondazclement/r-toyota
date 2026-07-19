/**
 * Rendu gravé de la partition — Verovio (WASM, chargé à la demande).
 *
 * Le MusicXML servi sous URL signée est gravé côté client en SVG, présenté
 * sur fond « papier » comme sur un pupitre. Verovio (~7 Mo, LGPL-3.0 —
 * ADR-0005) n'est téléchargé que lorsque la partition est visible ; le module
 * WASM est instancié une seule fois puis partagé entre morceaux.
 */
import { useEffect, useState } from "react";

import type { VerovioToolkit } from "verovio/esm";

import { TuningSpinner } from "./ui";

let toolkitPromise: Promise<VerovioToolkit> | null = null;

async function sharedToolkit(): Promise<VerovioToolkit> {
  toolkitPromise ??= (async () => {
    const [{ default: createVerovioModule }, { VerovioToolkit: Toolkit }] = await Promise.all([
      import("verovio/wasm"),
      import("verovio/esm"),
    ]);
    return new Toolkit(await createVerovioModule());
  })();
  return toolkitPromise;
}

const MAX_PAGES = 8;

export function EngravedScore({ musicxmlUrl }: { musicxmlUrl: string }) {
  const [pages, setPages] = useState<string[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    setPages(null);
    setError(null);
    (async () => {
      const response = await fetch(musicxmlUrl, { credentials: "include" });
      if (!response.ok) throw new Error(`MusicXML indisponible (${response.status})`);
      const xml = await response.text();
      const toolkit = await sharedToolkit();
      if (cancelled) return;
      // Le toolkit est partagé : options (re)posées avant chaque gravure.
      toolkit.setOptions({
        adjustPageHeight: true,
        breaks: "smart",
        footer: "none",
        header: "none",
        pageWidth: 1800,
        pageMarginLeft: 40,
        pageMarginRight: 40,
        pageMarginTop: 40,
        scale: 38,
        svgViewBox: true,
      });
      if (!toolkit.loadData(xml)) throw new Error("Verovio n'a pas pu lire le MusicXML");
      const count = Math.min(toolkit.getPageCount(), MAX_PAGES);
      const rendered: string[] = [];
      for (let page = 1; page <= count; page += 1) {
        rendered.push(toolkit.renderToSVG(page));
      }
      if (!cancelled) setPages(rendered);
    })().catch((cause: unknown) => {
      if (!cancelled) setError(cause instanceof Error ? cause.message : String(cause));
    });
    return () => {
      cancelled = true;
    };
  }, [musicxmlUrl]);

  if (error) {
    return (
      <p className="text-sm text-faint">
        Gravure indisponible : {error}. La partition reste téléchargeable ci-dessus.
      </p>
    );
  }
  if (pages === null) {
    return <TuningSpinner label="Gravure de la partition…" />;
  }

  return (
    <div className="space-y-4">
      {pages.map((svg, index) => (
        <div
          key={index}
          className="overflow-x-auto rounded-xl border border-line bg-[#F6F1E7] p-4
            text-[#1A1712] shadow-inner [&_svg]:h-auto [&_svg]:w-full"
          // SVG produit localement par Verovio à partir du MusicXML du serveur.
          dangerouslySetInnerHTML={{ __html: svg }}
        />
      ))}
    </div>
  );
}
