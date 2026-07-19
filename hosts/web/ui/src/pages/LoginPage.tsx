import * as Label from "@radix-ui/react-label";
import { useMutation } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";
import { useNavigate } from "react-router-dom";

import { ApiError, auth } from "../api/client";
import { useAuthStore } from "../store/auth";

export function LoginPage() {
  const navigate = useNavigate();
  const setEmail = useAuthStore((state) => state.setEmail);
  const [email, setEmailField] = useState("");
  const [password, setPassword] = useState("");

  const login = useMutation({
    mutationFn: () => auth.login(email, password),
    onSuccess: () => {
      setEmail(email);
      void navigate("/projects");
    },
  });

  const onSubmit = (event: FormEvent) => {
    event.preventDefault();
    login.mutate();
  };

  return (
    <main className="flex min-h-screen items-center justify-center bg-neutral-50">
      <form
        onSubmit={onSubmit}
        className="w-full max-w-sm space-y-4 rounded-xl border border-neutral-200 bg-white p-8 shadow-sm"
      >
        <h1 className="text-2xl font-semibold text-neutral-900">Orphée</h1>

        <div className="space-y-1">
          <Label.Root htmlFor="email" className="text-sm font-medium text-neutral-700">
            Adresse e-mail
          </Label.Root>
          <input
            id="email"
            type="email"
            required
            autoComplete="username"
            value={email}
            onChange={(event) => setEmailField(event.target.value)}
            className="w-full rounded-md border border-neutral-300 px-3 py-2 text-sm focus:border-neutral-900 focus:outline-none"
          />
        </div>

        <div className="space-y-1">
          <Label.Root htmlFor="password" className="text-sm font-medium text-neutral-700">
            Mot de passe
          </Label.Root>
          <input
            id="password"
            type="password"
            required
            autoComplete="current-password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            className="w-full rounded-md border border-neutral-300 px-3 py-2 text-sm focus:border-neutral-900 focus:outline-none"
          />
        </div>

        {login.error && (
          <p role="alert" className="text-sm text-red-600">
            {login.error instanceof ApiError && login.error.status === 401
              ? "Identifiants invalides."
              : `Erreur : ${login.error.message}`}
          </p>
        )}

        <button
          type="submit"
          disabled={login.isPending}
          className="w-full rounded-md bg-neutral-900 px-4 py-2 text-sm font-medium text-white hover:bg-neutral-700 disabled:opacity-50"
        >
          {login.isPending ? "Connexion…" : "Se connecter"}
        </button>
      </form>
    </main>
  );
}
