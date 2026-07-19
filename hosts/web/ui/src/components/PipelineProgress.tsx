/** Progression d'analyse, façon chaîne de production de studio. */
import type { Job } from "../api/client";

const STEP_LABELS: Record<string, string> = {
  decode: "Décodage",
  separate: "Séparation des pistes",
  rhythm: "Battue & tempo",
  transcribe: "Transcription",
  tonal: "Tonalité & accords",
  quantize: "Partition",
};

export function PipelineProgress({ job }: { job: Job }) {
  return (
    <ol className="space-y-3">
      {job.steps.map((step) => {
        const label = STEP_LABELS[step.name] ?? step.name;
        const pct = Math.round(step.progress_permille / 10);
        return (
          <li key={step.name} className="rounded-lg border border-line bg-raised px-4 py-3">
            <div className="mb-2 flex items-center justify-between text-sm">
              <span className="flex items-center gap-2 text-ink">
                <StateDot state={step.state} />
                {label}
                {step.cached && (
                  <span className="rounded border border-line px-1.5 py-0.5 text-[0.65rem]
                    uppercase tracking-wider text-muted">
                    cache
                  </span>
                )}
              </span>
              <span className="text-xs text-muted tabular-nums">
                {step.state === "succeeded" ? "terminé" : step.state === "failed" ? "échec" : `${pct} %`}
              </span>
            </div>
            <div className="h-1.5 overflow-hidden rounded-full bg-overlay">
              <div
                className="h-full rounded-full transition-all duration-300"
                style={{
                  width: `${step.state === "succeeded" ? 100 : pct}%`,
                  background:
                    step.state === "failed"
                      ? "var(--color-danger)"
                      : "linear-gradient(90deg, var(--color-accent-dim), var(--color-accent))",
                }}
              />
            </div>
            {step.message && step.state === "failed" && (
              <p className="mt-2 text-xs text-danger">{step.message}</p>
            )}
          </li>
        );
      })}
      {job.state === "failed" && job.error && (
        <li className="rounded-lg border border-danger/40 bg-danger/5 px-4 py-3 text-sm text-danger">
          {job.error}
        </li>
      )}
    </ol>
  );
}

function StateDot({ state }: { state: string }) {
  const color =
    state === "succeeded"
      ? "var(--color-ok)"
      : state === "failed"
        ? "var(--color-danger)"
        : state === "running"
          ? "var(--color-accent)"
          : "var(--color-faint)";
  return (
    <span
      className={state === "running" ? "animate-pulse" : ""}
      style={{
        display: "inline-block",
        width: 8,
        height: 8,
        borderRadius: 9999,
        background: color,
      }}
      aria-hidden
    />
  );
}
