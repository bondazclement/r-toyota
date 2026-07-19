import { type DragEvent, useRef, useState } from "react";

import { TuningSpinner } from "./ui";

const ACCEPT =
  ".mp3,.m4a,.mp4,.aac,.wav,.flac,.ogg,.opus,.wma,.aiff,.aif,.alac,.ape,.mkv,.webm,.mov";

export function Dropzone({
  onFile,
  busy,
}: {
  onFile: (file: File) => void;
  busy: boolean;
}) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [dragOver, setDragOver] = useState(false);

  const onDrop = (event: DragEvent) => {
    event.preventDefault();
    setDragOver(false);
    const file = event.dataTransfer.files[0];
    if (file) onFile(file);
  };

  return (
    <div
      role="button"
      tabIndex={0}
      aria-label="Déposer un fichier audio"
      onClick={() => inputRef.current?.click()}
      onKeyDown={(e) => e.key === "Enter" && inputRef.current?.click()}
      onDragOver={(e) => {
        e.preventDefault();
        setDragOver(true);
      }}
      onDragLeave={() => setDragOver(false)}
      onDrop={onDrop}
      className={`staff-backdrop flex cursor-pointer flex-col items-center gap-3 rounded-xl
        border border-dashed px-8 py-10 text-center transition-colors
        ${dragOver ? "border-accent bg-accent/5" : "border-line-strong hover:border-accent-dim"}`}
    >
      {busy ? (
        <TuningSpinner label="Envoi du morceau…" />
      ) : (
        <>
          <svg
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.6"
            strokeLinecap="round"
            className="h-8 w-8 text-accent"
            aria-hidden
          >
            {/* double croche */}
            <path d="M9 18.5V5l10-2v13.5" />
            <path d="M9 9l10-2" />
            <circle cx="6.5" cy="18.5" r="2.5" />
            <circle cx="16.5" cy="16.5" r="2.5" />
          </svg>
          <p className="text-sm text-ink">
            Déposer un morceau, ou <span className="text-accent underline">parcourir</span>
          </p>
          <p className="text-xs text-faint">
            mp3, m4a, wav, flac, ogg, opus, aiff, vidéo… — 200 Mo max, 15 min max
          </p>
        </>
      )}
      <input
        ref={inputRef}
        type="file"
        accept={ACCEPT}
        className="hidden"
        onChange={(e) => {
          const file = e.target.files?.[0];
          if (file) onFile(file);
          e.target.value = "";
        }}
      />
    </div>
  );
}
