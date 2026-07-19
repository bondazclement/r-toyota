import { useParams } from "react-router-dom";

export function TrackPage() {
  const { trackId } = useParams();
  return (
    <main className="mx-auto max-w-4xl p-8">
      <h1 className="text-2xl font-semibold text-neutral-900">Morceau {trackId}</h1>
      <p className="mt-4 text-neutral-500">
        Stems, partition et appariements d'instruments arrivent aux jalons M1–M4.
      </p>
    </main>
  );
}
