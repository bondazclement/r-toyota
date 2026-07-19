/**
 * Client HTTP minimal de l'API Orphée (cookie de session inclus).
 * Les types de réponse suivent l'OpenAPI exposé sous /api/v1/openapi.json.
 */

const API_BASE = "/api/v1";

export class ApiError extends Error {
  constructor(
    public readonly status: number,
    message: string,
  ) {
    super(message);
  }
}

export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  const { headers, ...rest } = init;
  const response = await fetch(`${API_BASE}${path}`, {
    credentials: "include",
    ...rest,
    // Fusionné après le spread : un appelant peut ajouter des en-têtes sans
    // perdre Content-Type ni credentials.
    headers: { "Content-Type": "application/json", ...headers },
  });
  if (!response.ok) {
    let detail = response.statusText;
    try {
      const body = (await response.json()) as { detail?: string };
      if (body.detail) detail = body.detail;
    } catch {
      // corps non-JSON : on garde statusText
    }
    throw new ApiError(response.status, detail);
  }
  if (response.status === 204) {
    return undefined as T;
  }
  return (await response.json()) as T;
}

export interface CurrentUser {
  email: string;
}

export const auth = {
  login: (email: string, password: string) =>
    api<{ access_token: string }>("/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    }),
  logout: () => api<void>("/auth/logout", { method: "POST" }),
  me: () => api<CurrentUser>("/auth/me"),
};
