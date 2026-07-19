import { useQuery, useQueryClient } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { Link, useNavigate } from "react-router-dom";

import { auth } from "../api/client";
import { Lyre, Wordmark } from "../brand/Lyre";

export function AppShell({ children }: { children: ReactNode }) {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { data: me } = useQuery({ queryKey: ["me"], queryFn: auth.me });

  const logout = async () => {
    await auth.logout();
    queryClient.removeQueries({ queryKey: ["me"] });
    void navigate("/login");
  };

  return (
    <div className="min-h-screen bg-bg">
      <header className="sticky top-0 z-10 border-b border-line bg-bg/90 backdrop-blur">
        <div className="mx-auto flex max-w-5xl items-center justify-between px-6 py-3">
          <Link to="/projects" className="flex items-center gap-3 text-accent">
            <Lyre className="h-7 w-7" />
            <Wordmark compact />
          </Link>
          <div className="flex items-center gap-4 text-sm">
            <Link to="/instruments" className="text-muted transition-colors hover:text-ink">
              Instruments
            </Link>
            <span className="hidden text-muted sm:block">{me?.email}</span>
            <button
              type="button"
              onClick={() => void logout()}
              className="rounded-md border border-line px-3 py-1.5 text-muted transition-colors
                hover:border-line-strong hover:text-ink"
            >
              Se déconnecter
            </button>
          </div>
        </div>
      </header>
      <main className="mx-auto max-w-5xl px-6 py-10">{children}</main>
      <footer className="mx-auto max-w-5xl px-6 pb-8 pt-16 text-xs text-faint">
        Orphée — du serveur au clavier de scène. Format ouvert « .orph », PPQ 960.
      </footer>
    </div>
  );
}
