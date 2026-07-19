/**
 * Pré-écoute d'un instrument (mp3 rendu à la demande côté serveur).
 * Un seul aperçu joue à la fois : l'élément audio est partagé au module.
 */
import { useEffect, useState } from "react";

let shared: HTMLAudioElement | null = null;
let currentUrl = "";
const listeners = new Set<() => void>();

function notify() {
  for (const listener of listeners) listener();
}

function toggle(url: string) {
  if (shared && currentUrl === url && !shared.paused) {
    shared.pause();
    notify();
    return;
  }
  shared?.pause();
  shared = new Audio(url);
  currentUrl = url;
  shared.addEventListener("ended", notify);
  shared.addEventListener("pause", notify);
  void shared.play().then(notify, notify);
}

export function PreviewButton({ url, label = "Écouter" }: { url: string; label?: string }) {
  const [, setTick] = useState(0);
  useEffect(() => {
    const listener = () => setTick((t) => t + 1);
    listeners.add(listener);
    return () => {
      listeners.delete(listener);
    };
  }, []);

  const playing = currentUrl === url && shared !== null && !shared.paused;
  return (
    <button
      type="button"
      onClick={() => toggle(url)}
      aria-label={playing ? "Arrêter la pré-écoute" : label}
      title={playing ? "Arrêter" : label}
      className={`inline-flex h-8 w-8 items-center justify-center rounded-full border
        transition-colors ${
          playing
            ? "border-accent bg-accent/15 text-accent"
            : "border-line text-muted hover:border-accent-dim hover:text-ink"
        }`}
    >
      {playing ? (
        <svg viewBox="0 0 24 24" className="h-3.5 w-3.5" fill="currentColor" aria-hidden>
          <rect x="6" y="6" width="4" height="12" rx="1" />
          <rect x="14" y="6" width="4" height="12" rx="1" />
        </svg>
      ) : (
        <svg viewBox="0 0 24 24" className="h-3.5 w-3.5" fill="currentColor" aria-hidden>
          <path d="M8 5.5v13l11-6.5z" />
        </svg>
      )}
    </button>
  );
}
