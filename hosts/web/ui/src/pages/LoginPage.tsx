import { useMutation } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";
import { useNavigate } from "react-router-dom";

import { ApiError, auth } from "../api/client";
import { Lyre } from "../brand/Lyre";
import { Button, TextField } from "../components/ui";

export function LoginPage() {
  const navigate = useNavigate();
  const [email, setEmailField] = useState("");
  const [password, setPassword] = useState("");

  const login = useMutation({
    mutationFn: () => auth.login(email, password),
    onSuccess: () => {
      void navigate("/projects");
    },
  });

  const onSubmit = (event: FormEvent) => {
    event.preventDefault();
    login.mutate();
  };

  return (
    <main className="staff-backdrop flex min-h-screen items-center justify-center bg-bg px-4">
      <div className="w-full max-w-sm">
        <div className="mb-8 flex flex-col items-center gap-4 text-center">
          <span className="text-accent">
            <Lyre className="h-14 w-14" />
          </span>
          <div>
            <h1
              className="font-display text-4xl text-ink"
              style={{ fontWeight: 560, fontVariationSettings: '"opsz" 60' }}
            >
              Orphée
            </h1>
            <p className="mt-2 text-sm text-muted">
              D'un enregistrement, retrouver chaque instrument.
            </p>
          </div>
        </div>

        <form
          onSubmit={onSubmit}
          className="space-y-4 rounded-xl border border-line bg-surface p-7 shadow-2xl shadow-black/40"
        >
          <TextField
            label="Adresse e-mail"
            id="email"
            type="email"
            required
            autoComplete="username"
            value={email}
            onChange={(event) => setEmailField(event.target.value)}
          />
          <TextField
            label="Mot de passe"
            id="password"
            type="password"
            required
            autoComplete="current-password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
          />

          {login.error && (
            <p role="alert" className="text-sm text-danger">
              {login.error instanceof ApiError && login.error.status === 401
                ? "Identifiants invalides."
                : `Erreur : ${login.error.message}`}
            </p>
          )}

          <Button type="submit" disabled={login.isPending} className="w-full">
            {login.isPending ? "Connexion…" : "Entrer dans le studio"}
          </Button>
        </form>

        <p className="mt-6 text-center text-xs text-faint">
          Séparation de pistes · partitions · grilles d'accords · instruments
        </p>
      </div>
    </main>
  );
}
