import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate, useParams } from "react-router-dom";

import { type Track, projects, tracks } from "../api/client";
import { AppShell } from "../components/AppShell";
import { Dropzone } from "../components/Dropzone";
import { Card, EmptyState, TuningSpinner } from "../components/ui";

const STATUS_LABELS: Record<Track["status"], string> = {
  new: "Nouveau",
  uploaded: "Déposé",
  queued: "En file",
  analyzing: "Analyse…",
  ready: "Prêt",
  failed: "Échec",
};

export function ProjectPage() {
  const { projectId = "" } = useParams();
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const trackList = useQuery({
    queryKey: ["project-tracks", projectId],
    queryFn: () => projects.tracks(projectId),
  });

  const upload = useMutation({
    mutationFn: async (file: File) => {
      const track = await projects.upload(projectId, file);
      await tracks.analyze(track.id);
      return track;
    },
    onSuccess: (track) => {
      void queryClient.invalidateQueries({ queryKey: ["project-tracks", projectId] });
      void navigate(`/tracks/${track.id}`);
    },
  });

  return (
    <AppShell>
      <nav className="mb-6 text-sm text-muted">
        <Link to="/projects" className="hover:text-ink">
          Projets
        </Link>{" "}
        <span className="text-faint">/</span> <span className="text-ink">Morceaux</span>
      </nav>

      <div className="mb-8">
        <Dropzone onFile={(file) => upload.mutate(file)} busy={upload.isPending} />
        {upload.error && (
          <p role="alert" className="mt-3 text-sm text-danger">
            {upload.error.message}
          </p>
        )}
      </div>

      {trackList.isPending && <TuningSpinner label="Lecture des bandes…" />}

      {trackList.data && trackList.data.length === 0 && (
        <EmptyState title="Ce projet est une page blanche.">
          Déposez un enregistrement ci-dessus — mp3, wav, flac, même une vidéo — et Orphée en
          tirera les pistes séparées.
        </EmptyState>
      )}

      <div className="space-y-3">
        {trackList.data?.map((track) => (
          <Link key={track.id} to={`/tracks/${track.id}`} className="block group">
            <Card className="flex items-center justify-between px-5 py-4 transition-colors
              group-hover:border-accent-dim">
              <div>
                <p className="font-medium text-ink">{track.title || track.original_filename}</p>
                <p className="mt-0.5 text-xs text-faint">{track.original_filename}</p>
              </div>
              <StatusChip status={track.status} />
            </Card>
          </Link>
        ))}
      </div>
    </AppShell>
  );
}

function StatusChip({ status }: { status: Track["status"] }) {
  const tone =
    status === "ready"
      ? "text-ok border-ok/40 bg-ok/10"
      : status === "failed"
        ? "text-danger border-danger/40 bg-danger/10"
        : status === "analyzing" || status === "queued"
          ? "text-accent border-accent/40 bg-accent/10"
          : "text-muted border-line";
  return (
    <span className={`rounded-full border px-2.5 py-1 text-xs ${tone}`}>
      {STATUS_LABELS[status]}
    </span>
  );
}
