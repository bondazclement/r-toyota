import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";

import { LoginPage } from "./LoginPage";

function renderLogin() {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={["/login"]}>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route path="/projects" element={<p>page projets</p>} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

afterEach(() => {
  vi.restoreAllMocks();
});

describe("LoginPage", () => {
  it("se connecte et navigue vers les projets", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify({ access_token: "jeton", token_type: "bearer" }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    );

    renderLogin();
    await userEvent.type(screen.getByLabelText("Adresse e-mail"), "clement@example.org");
    await userEvent.type(screen.getByLabelText("Mot de passe"), "correct-horse");
    await userEvent.click(screen.getByRole("button", { name: "Entrer dans le studio" }));

    expect(await screen.findByText("page projets")).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/v1/auth/login",
      expect.objectContaining({ method: "POST", credentials: "include" }),
    );
  });

  it("affiche une erreur sur identifiants invalides", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify({ detail: "identifiants invalides" }), { status: 401 }),
    );

    renderLogin();
    await userEvent.type(screen.getByLabelText("Adresse e-mail"), "clement@example.org");
    await userEvent.type(screen.getByLabelText("Mot de passe"), "faux");
    await userEvent.click(screen.getByRole("button", { name: "Entrer dans le studio" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Identifiants invalides.");
  });
});
