const BASE = "/api";

export interface Names { first_name: string; last_name: string }
export interface User extends Names { email: string; role: "admin" | "client" }
export interface Client extends Names { id: string; email: string; active: boolean }
export interface Credentials { email: string; password: string }

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  return (await send(path, init)).json() as Promise<T>;
}

async function send(path: string, init: RequestInit = {}): Promise<Response> {
  const headers = new Headers(init.headers);
  headers.set("X-SciForecast", "1");
  if (init.body) headers.set("Content-Type", "application/json");
  let res: Response;
  try {
    res = await fetch(BASE + path, { ...init, headers });
  } catch {
    throw new ApiError(0, "Le service est momentanément indisponible. Réessayez dans quelques instants.");
  }
  if (!res.ok) {
    if (res.status === 401 && (!path.startsWith("/auth/") || path.startsWith("/auth/clients") || path === "/auth/profile" || path === "/auth/email/confirm")) window.dispatchEvent(new Event("signed-out"));
    let detail = res.statusText;
    try {
      const body = await res.json();
      detail = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
    } catch {
      /* corps non JSON */
    }
    throw new ApiError(res.status, detail);
  }
  return res;
}

// --- types (sous-ensemble des réponses de l'API) ---------------------------------

export interface Health { status: string; version: string; auth_required: boolean }
export interface SessionSummary { id: string; query: string; status: string; started_at: string; retained: number }
export interface Job {
  id: string; kind: string; status: string; session_id: string | null; created_at: string;
  finished_at: string | null; errors: string[]; cancel_requested: boolean; progress?: string[];
}
export type PipelineStep = "ingest" | "fiches" | "synthesis" | "trends";
export interface Paper {
  rank: number; openalex_id: string; doi: string | null; title: string; publication_year: number;
  authors?: string[]; venue: string | null; access_status: string; license: string | null;
  is_retracted: boolean; landing_page_url: string | null; cited_by_count: number; has_fiche?: boolean;
}
export interface PapersPage {
  total: number; offset: number; limit: number; items: Paper[];
  session_total: number; with_fiche: number; years: [number, number] | null;
  // Mots-clés OpenAlex communs à au moins deux des articles filtrés (absents des anciennes sessions).
  keywords_available?: boolean; shared_keywords?: { keyword: string; count: number }[];
}
// Avant la synthèse : les articles choisis partagent-ils des mots-clés OpenAlex ? (indication, pas une certitude)
export interface SelectionCheck {
  verdict: "related" | "partial" | "broad" | "unrelated" | "unknown"; total: number; checked: number;
  shared: { keyword: string; count: number; session_count?: number; broad?: boolean }[];
  isolated: { openalex_id: string; title: string }[]; unchecked: { openalex_id: string; title: string }[];
  session_total?: number; with_fiche?: number; descriptive?: { openalex_id: string; title: string }[];
}
export interface PapersQuery {
  access?: string; limit?: number; offset?: number; sort?: "rank" | "year" | "citations"; order?: "asc" | "desc";
  year_min?: number; year_max?: number; has_fiche?: boolean; q?: string; keyword?: string;
}
export interface Claim {
  statement: string; kind: string; chunk_ids: string[]; quotes: string[]; support?: string | null;
  repaired_from?: string | null;
}
export interface Fiche {
  title: string; authors: string[]; year: number; doi: string | null; venue: string | null;
  access_status: string; content_level: string; warning: string | null; model: string; prompt_version: string;
  critic_model: string | null; unsupported?: Rejection[];
  critic_status?: "done" | "failed" | "not_run";
  content: {
    objective: Claim | null; method: Claim | null; data_context: Claim | null;
    results: Claim[]; limitations: Claim[]; perspectives: Claim[];
  };
}
export interface Rejection { field: string; reason: string; claim: Record<string, unknown> }
export interface PaperDetail {
  openalex_id: string; doi: string | null; title: string; publication_year: number; access_status: string;
  landing_page_url: string | null; abstract: string | null; authors?: string[]; venue: string | null;
  cited_by_count?: number; type: string | null; is_retracted?: boolean; rank?: number;
}
export interface Analysis {
  session_id: string; status: string; fiches_version: string | null; fiche: Fiche | null; paper: PaperDetail;
}
export interface Sentence {
  text: string; claim_ids: string[]; n_papers: number;
  sources?: Record<string, string[]>; source_titles?: Record<string, string>;
}
export interface Relation {
  kind: "contradiction" | "nuance"; topic: string; side_a: string[]; side_b: string[]; explanation: string;
  conditions: string; origin: string; validation: string | null; validator_note: string | null;
}
export interface ThemeSynthesis {
  theme: { theme_id: string; label: string; definition: string; claim_ids: string[]; secondary_claim_ids: string[] };
  n_papers: number; evidence: Record<string, number>;
  summary: Sentence[]; shared_points: Sentence[]; relations: Relation[]; gaps: Sentence[];
  contributions?: Sentence[]; // synthesis-v3
}
export interface CoverageRow { paper_id: string; claims: number; cited: number; status: string; reason: string }
export interface SynthesisResponse {
  synthesis: {
    version: string; fiches_version: string; writer_model: string; validator_model: string; generated_at: string;
    topic_label?: string; themes: ThemeSynthesis[]; cross_relations: Relation[];
    selected_paper_ids?: string[] | null;
  };
  coverage: CoverageRow[] | null;
}
export interface YearPoint {
  year: number; counts: Record<string, number>; share: number | null; share_all?: number | null;
  complete: boolean; coverage_break: boolean;
  denominator_change?: number | null; denominator_break?: boolean;
  comparison?: {until: string; previous_until: string; previous_subject: number; previous_total: number} | null;
}
export interface ForecastPoint {
  horizon?: number; error_count?: number;
  year: number; value: number; low: number | null; high: number | null; model: string;
  bias?: "under" | "over" | null;  // sens commun de toutes les erreurs passées du modèle
}
export interface ModelScore { model: string; n: number; mae: number; mape: number | null; wins?: number; eligible?: boolean; beats_baseline: boolean }
export interface KeywordTrend {
  label: string; shares: Record<string, number | null>; status: string;
  start_count?: number | null; end_count: number | null; growth: number | null; decline: number | null;
}
export interface ForecastsResponse {
  session_query: string; trend_query: string; same_query: boolean; chosen_model: string | null; chosen_reason: string;
  by_horizon?: Record<string, { horizon: number; chosen_model: string; chosen_reason: string; scores: ModelScore[]; comparison_cutoffs: number[] }>;
  evaluation?: {method: string; horizon: number; n: number; mae: number; bias: number; with_interval: number; in_interval: number}[];
  topic_label: string; reference_label: string; reference_subfield: string; inferred_profile: boolean;
  tested: boolean; scores: ModelScore[]; forecast: ForecastPoint[]; baseline_forecast: ForecastPoint[]; series: YearPoint[];
  notes: string[];
  keywords: Record<string, { emerging: KeywordTrend[]; declining: KeywordTrend[];
    periods?: { start: number; end: number; total: number }[] }> | null;
}
export interface SearchFilters {
  query: string; year_start: number; year_end: number; types: string[]; languages: string[];
  keywords: string[]; min_citations: number | null; max_results: number;
}
export interface StepProgress {
  step: "fiches" | "synthesis"; state: "running" | "done" | "failed"; done: number; total: number;
  updated_at: string; failures?: number; current?: string; label?: string; detail?: string;
}
export interface CollectionProgress {
  state: "running" | "done"; stop_reason: string | null; target: number; valid: number; remaining: number;
  percent: number; examined: number; no_abstract: number; no_citation: number; off_topic: number;
  other: number; duplicates: number; pages: number; matching: number | null;
}

export interface Suggestion { label: string; works_count: number; corrected: boolean }

export const api = {
  status: () => request<{ setup_required: boolean; setup_enabled: boolean }>("/auth/status"),
  me: () => request<User>("/auth/me"),
  setup: (data: Credentials, key: string) => request<User>("/auth/setup", {
    method: "POST", headers: { Authorization: `Bearer ${key}` }, body: JSON.stringify(data),
  }),
  register: (data: Credentials) => request<User>("/auth/register", { method: "POST", body: JSON.stringify(data) }),
  login: (data: Credentials) => request<User>("/auth/login", { method: "POST", body: JSON.stringify(data) }),
  saveProfile: (names: Names) => request<User>("/auth/profile", { method: "PATCH", body: JSON.stringify(names) }),
  requestEmail: (email: string, password: string) =>
    request("/auth/email/request", { method: "POST", body: JSON.stringify({ email, password }) }),
  confirmEmail: (email: string, code: string) =>
    request("/auth/email/confirm", { method: "POST", body: JSON.stringify({ email, code }) }),
  requestReset: (email: string) => request("/auth/reset/request", { method: "POST", body: JSON.stringify({ email }) }),
  confirmReset: (email: string, code: string, replacement: string) =>
    request("/auth/reset/confirm", { method: "POST", body: JSON.stringify({ email, code, replacement }) }),
  changePassword: (current: string, replacement: string) =>
    request("/auth/password", { method: "POST", body: JSON.stringify({ current, replacement }) }),
  logout: () => request("/auth/logout", { method: "POST" }),
  clients: () => request<Client[]>("/auth/clients"),
  setAccess: (id: string, active: boolean) =>
    request(`/auth/clients/${id}`, { method: "PATCH", body: JSON.stringify({ active }) }),
  suggestions: (q: string, signal?: AbortSignal) =>
    request<{ suggestions: Suggestion[] }>(`/suggestions?q=${encodeURIComponent(q)}`, { signal }),
  health: () => request<Health>("/health"),
  sessions: () => request<SessionSummary[]>("/research-sessions"),
  session: (id: string) => request<{ session: Record<string, any> | null; jobs: Job[] }>(`/research-sessions/${id}`),
  createSession: (filters: SearchFilters, max_cost_usd?: number) =>
    request<Job>("/research-sessions", { method: "POST", body: JSON.stringify({ filters, max_cost_usd }) }),
  job: (id: string) => request<Job>(`/jobs/${id}`),
  pipelineProgress: (sessionId: string) =>
    request<{ fiches: StepProgress | null; synthesis: StepProgress | null }>(`/sessions/${sessionId}/pipeline/progress`),
  // Objet vide si la session n'a pas de progression enregistrée.
  progress: (sessionId: string) => request<CollectionProgress>(`/research-sessions/${sessionId}/progress`),
  cancelJob: (id: string) => request<Job>(`/jobs/${id}/cancel`, { method: "POST" }),
  papers: (id: string, params: PapersQuery = {}) => {
    const q = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => v !== undefined && v !== "" && q.set(k, String(v)));
    return request<PapersPage>(`/sessions/${id}/papers?${q}`);
  },
  selectionCheck: (sessionId: string, paperIds: string[]) =>
    request<SelectionCheck>(`/sessions/${sessionId}/selection-check?papers=${encodeURIComponent(paperIds.join(","))}`),
  analysis: (paperId: string, sessionId?: string) =>
    request<Analysis>(`/papers/${paperId}/analysis${sessionId ? `?session_id=${sessionId}` : ""}`),
  synthesis: (id: string) => request<SynthesisResponse>(`/sessions/${id}/synthesis`),
  forecasts: (id: string) => request<ForecastsResponse>(`/sessions/${id}/forecasts`),
  report: (id: string) => request<Record<string, any>>(`/sessions/${id}/report`),
  pipeline: (id: string, steps: PipelineStep[], ingest_limit: number, fiches_limit: number, paper_ids?: string[]) =>
    request<Job>(`/sessions/${id}/pipeline`, {
      method: "POST", body: JSON.stringify({ steps, ingest_limit, fiches_limit, paper_ids }),
    }),
  reportPdf: async (id: string) => (await send(`/sessions/${id}/report.pdf`)).blob(),
};
