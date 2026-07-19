import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";
import { Link } from "react-router-dom";

import { projects } from "../api/client";
import { AppShell } from "../components/AppShell";
import { Button, Card, EmptyState, SectionTitle, TuningSpinner } from "../components/ui";

export function ProjectsPage() {
  const queryClient = useQueryClient();
  const list = useQuery({ queryKey: ["projects"], queryFn: projects.list });
  const [name, setName] = useState("");

  const create = useMutation({
    mutationFn: () => projects.create(name.trim()),
    onSuccess: () => {
      setName("");
      void queryClient.invalidateQueries({ queryKey: ["projects"] });
    },
  });

  const onSubmit = (event: FormEvent) => {
    event.preventDefault();
    if (name.trim()) create.mutate();
  };

  return (
    <AppShell>
      <div className="mb-8 flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="font-display text-3xl text-ink" style={{ fontWeight: 540 }}>
            Projets
          </h1>
          <p className="mt-1 text-sm text-muted">
            Un projet par morceau, par répétition ou par album — comme des bandes sur une étagère.
          </p>
        </div>
        <form onSubmit={onSubmit} className="flex gap-2">
          <input
            aria-label="Nom du nouveau projet"
            placeholder="Nouveau projet…"
            value={name}
            onChange={(event) => setName(event.target.value)}
            className="w-56 rounded-md border border-line bg-raised px-3 py-2 text-sm text-ink
              placeholder:text-faint focus:border-accent-dim"
          />
          <Button type="submit" disabled={create.isPending || !name.trim()}>
            Créer
          </Button>
        </form>
      </div>

      {list.isPending && <TuningSpinner label="Ouverture du studio…" />}
      {list.error && <p className="text-sm text-danger">Erreur : {list.error.message}</p>}

      {list.data && list.data.length === 0 && (
        <EmptyState title="Aucun projet pour l'instant.">
          Créez votre premier projet, puis déposez-y un enregistrement : Orphée en séparera
          chaque instrument.
        </EmptyState>
      )}

      <div className="grid gap-4 sm:grid-cols-2">
        {list.data?.map((project) => (
          <Link key={project.id} to={`/projects/${project.id}`} className="group">
            <Card className="p-5 transition-colors group-hover:border-accent-dim">
              <div className="flex items-start justify-between">
                <SectionTitle>{project.name}</SectionTitle>
                <svg
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="1.6"
                  className="h-5 w-5 text-faint transition-colors group-hover:text-accent"
                  aria-hidden
                >
                  <path d="M9 6l6 6-6 6" />
                </svg>
              </div>
              <p className="mt-2 text-sm text-muted">
                {project.track_count === 0
                  ? "Aucun morceau"
                  : project.track_count === 1
                    ? "1 morceau"
                    : `${project.track_count} morceaux`}
              </p>
            </Card>
          </Link>
        ))}
      </div>
    </AppShell>
  );
}
