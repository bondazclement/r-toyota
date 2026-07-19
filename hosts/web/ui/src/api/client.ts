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

/** Qualités d'accords — mêmes noms que l'enum ChordQuality de score.fbs. */
export const CHORD_QUALITIES = [
  "N",
  "maj",
  "min",
  "dim",
  "aug",
  "sus2",
  "sus4",
  "7",
  "maj7",
  "min7",
  "min7b5",
  "6",
  "min6",
  "add9",
] as const;
export type ChordQuality = (typeof CHORD_QUALITIES)[number];

export interface Chord {
  start_tick: number;
  end_tick: number;
  root: number; // 0=C … 11=B
  quality: ChordQuality;
  bass: number | null; // inversion (`G/B`) ou null
  confidence: number;
  label: string; // notation lettrée : "Em", "G/B", "Cmaj7"
}

export interface KeyInfo {
  tonic: number;
  mode: number; // 0=majeur, 1=mineur
  label: string;
  confidence: number;
}

export interface ChordGridData {
  key: KeyInfo | null;
  chords: Chord[];
}

export interface ChordEdit {
  start_tick: number;
  end_tick: number;
  root: number;
  quality: ChordQuality;
  bass?: number | null;
  confidence?: number;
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
  chords: (trackId: string) => api<ChordGridData>(`/tracks/${trackId}/chords`),
  updateChords: (trackId: string, chords: ChordEdit[]) =>
    api<ChordGridData>(`/tracks/${trackId}/chords`, {
      method: "PATCH",
      body: JSON.stringify({ chords }),
    }),
};

export const jobs = {
  get: (jobId: string) => api<Job>(`/jobs/${jobId}`),
};

// --- Instruments (SPEC §7.4) + appariements (§4.8) --------------------------

export interface Instrument {
  id: string; // « fluidr3-gm.yamaha-grand-piano »
  name: string;
  family: string; // taxonomie pointée
  license: string;
  library: string;
  engine: string;
  indexed: boolean;
  preview_url: string;
}

export interface InstrumentDetail extends Instrument {
  source_kind: string;
  render_count: number;
}

export interface InstrumentMatch {
  instrument_id: string;
  name: string;
  library: string;
  family: string;
  license: string;
  score: number;
  embedding_cosine: number;
  descriptor_similarity: number;
  explanation: string[];
  preview_url: string;
}

export interface StemMatches {
  stem: StemKind;
  matches: InstrumentMatch[];
}

export const instruments = {
  list: (filters: { family?: string; q?: string; license?: string } = {}) => {
    const params = new URLSearchParams();
    if (filters.family) params.set("family", filters.family);
    if (filters.q) params.set("q", filters.q);
    if (filters.license) params.set("license", filters.license);
    const query = params.toString();
    return api<Instrument[]>(`/instruments${query ? `?${query}` : ""}`);
  },
  detail: (instrumentId: string) => api<InstrumentDetail>(`/instruments/${instrumentId}`),
  reindex: (instrumentId: string) =>
    api<{ fingerprints: number }>(`/instruments/${instrumentId}/reindex`, { method: "POST" }),
};

export const matches = {
  ofTrack: (trackId: string) => api<StemMatches[]>(`/tracks/${trackId}/matches`),
};
