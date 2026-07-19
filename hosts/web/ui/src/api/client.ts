/**
 * Client HTTP de l'API Orphée (cookie de session inclus).
 * Les types suivent l'OpenAPI exposé sous /api/v1/openapi.json.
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
  const isForm = rest.body instanceof FormData;
  const response = await fetch(`${API_BASE}${path}`, {
    credentials: "include",
    ...rest,
    // Fusionné après le spread : un appelant peut ajouter des en-têtes sans
    // perdre Content-Type ni credentials. (FormData fixe son propre boundary.)
    headers: {
      ...(isForm ? {} : { "Content-Type": "application/json" }),
      ...(headers as Record<string, string> | undefined),
    },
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

// --- Types (miroir des schémas pydantic de l'API) ---------------------------

export interface CurrentUser {
  email: string;
}

export interface Project {
  id: string;
  name: string;
  track_count: number;
}

export type TrackStatus = "new" | "uploaded" | "queued" | "analyzing" | "ready" | "failed";

export interface Track {
  id: string;
  project_id: string;
  title: string;
  original_filename: string;
  status: TrackStatus;
}

export type StemKind = "drums" | "bass" | "vocals" | "guitar" | "piano" | "other";

export interface Stem {
  kind: StemKind;
  present: boolean;
  rms_centi_dbfs: number;
  separator: string;
  url: string;
}

export interface JobStep {
  name: string;
  state: "pending" | "running" | "succeeded" | "failed";
  progress_permille: number;
  message: string;
  cached: boolean;
}

export interface Job {
  id: string;
  state: "pending" | "running" | "succeeded" | "failed";
  error: string;
  steps: JobStep[];
}

export interface AudioAsset {
  codec: string;
  container: string;
  duration_us: number;
  sample_rate: number;
  channels: number;
  source_channels: number;
  lufs_centi: number | null;
  title: string;
  artist: string;
}

export interface ScoreInfo {
  tempo_bpm: number;
  note_count: number;
  urls: { orph: string; musicxml: string; midi: string; json: string };
}

export interface TrackDetail extends Track {
  asset: AudioAsset | null;
  job: Job | null;
  stems: Stem[];
  score: ScoreInfo | null;
}

// --- Appels -----------------------------------------------------------------

export const auth = {
  login: (email: string, password: string) =>
    api<{ access_token: string }>("/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    }),
  logout: () => api<void>("/auth/logout", { method: "POST" }),
  me: () => api<CurrentUser>("/auth/me"),
};

export const projects = {
  list: () => api<Project[]>("/projects"),
  create: (name: string) =>
    api<Project>("/projects", { method: "POST", body: JSON.stringify({ name }) }),
  tracks: (projectId: string) => api<Track[]>(`/projects/${projectId}/tracks`),
  upload: (projectId: string, file: File) => {
    const form = new FormData();
    form.append("file", file);
    return api<Track>(`/projects/${projectId}/tracks`, { method: "POST", body: form });
  },
};

export const tracks = {
  detail: (trackId: string) => api<TrackDetail>(`/tracks/${trackId}`),
  analyze: (trackId: string) =>
    api<{ job_id: string }>(`/tracks/${trackId}/analyze`, { method: "POST" }),
  stems: (trackId: string) => api<Stem[]>(`/tracks/${trackId}/stems`),
};

export const jobs = {
  get: (jobId: string) => api<Job>(`/jobs/${jobId}`),
};
