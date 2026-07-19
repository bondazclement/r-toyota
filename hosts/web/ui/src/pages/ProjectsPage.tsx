import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";

import { auth } from "../api/client";

export function ProjectsPage() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  // L'utilisateur courant vient du cache de la requête `me` (posée par RequireAuth).
  const { data: me } = useQuery({ queryKey: ["me"], queryFn: auth.me });

  const logout = async () => {
    await auth.logout();
    queryClient.removeQueries({ queryKey: ["me"] });
    void navigate("/login");
  };

  return (
    <main className="mx-auto max-w-4xl p-8">
      <header className="mb-8 flex items-center justify-between">
        <h1 className="text-2xl font-semibold text-neutral-900">Projets</h1>
        <div className="flex items-center gap-4 text-sm text-neutral-600">
          <span>{me?.email}</span>
          <button
            type="button"
            onClick={() => void logout()}
            className="rounded-md border border-neutral-300 px-3 py-1 hover:bg-neutral-100"
          >
            Se déconnecter
          </button>
        </div>
      </header>
      <p className="text-neutral-500">
        Aucun projet pour l'instant — l'upload de morceaux arrive au jalon M1.
      </p>
    </main>
  );
}
