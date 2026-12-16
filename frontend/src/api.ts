// Client de l'API SciForecast. Le jeton est saisi par l'utilisateur et gardé dans sessionStorage
// (effacé à la fermeture de l'onglet), jamais dans le code ni dans le dépôt.

const BASE = "/api";
const TOKEN_KEY = "sciforecast-token";

export const getToken = () => sessionStorage.getItem(TOKEN_KEY) ?? "";
export const setToken = (t: string) => sessionStorage.setItem(TOKEN_KEY, t.trim());
export const clearToken = () => sessionStorage.removeItem(TOKEN_KEY);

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
  const token = getToken();
  if (token) headers.set("Authorization", `Bearer ${token}`);
  if (init.body) headers.set("Content-Type", "application/json");
  let res: Response;
  try {
    res = await fetch(BASE + path, { ...init, headers });
  } catch {
    throw new ApiError(0, "API injoignable : est-elle démarrée (docker compose up -d) ?");
  }
  if (!res.ok) {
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
}
export interface PapersQuery {
  access?: string; limit?: number; offset?: number; sort?: "rank" | "year" | "citations"; order?: "asc" | "desc";
  year_min?: number; year_max?: number; has_fiche?: boolean; q?: string;
}
export interface Claim {
  statement: string; kind: string; chunk_ids: string[]; quotes: string[]; support?: string | null;
  repaired_from?: string | null;
}
export interface Fiche {
  title: string; authors: string[]; year: number; doi: string | null; venue: string | null;
  access_status: string; content_level: string; warning: string | null; model: string; prompt_version: string;
  critic_model: string | null; unsupported?: Rejection[];
  content: {
    objective: Claim | null; method: Claim | null; data_context: Claim | null;
    results: Claim[]; limitations: Claim[]; perspectives: Claim[];
  };
}
export interface Rejection { field: string; reason: string; claim: Record<string, unknown> }
export interface Analysis { session_id: string; status: string; fiches_version: string | null; fiche: Fiche | null }
export interface Sentence { text: string; claim_ids: string[]; n_papers: number }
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
  };
  coverage: CoverageRow[] | null;
}
export interface YearPoint { year: number; counts: Record<string, number>; share: number | null; complete: boolean; coverage_break: boolean }
export interface ForecastPoint { year: number; value: number; low: number | null; high: number | null; model: string }
export interface ModelScore { model: string; n: number; mae: number; mape: number; beats_baseline: boolean }
export interface KeywordTrend { label: string; shares: Record<string, number | null>; status: string; end_count: number | null; growth: number | null; decline: number | null }
export interface ForecastsResponse {
  session_query: string; trend_query: string; same_query: boolean; chosen_model: string; chosen_reason: string;
  topic_label: string; reference_label: string; reference_subfield: string; inferred_profile: boolean;
  tested: boolean; scores: ModelScore[]; forecast: ForecastPoint[]; baseline_forecast: ForecastPoint[]; series: YearPoint[];
  notes: string[];
  keywords: Record<string, { emerging: KeywordTrend[]; declining: KeywordTrend[];
    periods?: { start: number; end: number; total: number }[] }> | null;
}
export interface SearchFilters {
  query: string; year_start: number; year_end: number; types: string[]; languages: string[];
  access: "all" | "open" | "abstract"; min_citations: number | null; max_results: number;
}

export const api = {
  health: () => request<Health>("/health"),
  sessions: () => request<SessionSummary[]>("/research-sessions"),
  session: (id: string) => request<{ session: Record<string, any> | null; jobs: Job[] }>(`/research-sessions/${id}`),
  createSession: (filters: SearchFilters, max_cost_usd?: number) =>
    request<Job>("/research-sessions", { method: "POST", body: JSON.stringify({ filters, max_cost_usd }) }),
  job: (id: string) => request<Job>(`/jobs/${id}`),
  cancelJob: (id: string) => request<Job>(`/jobs/${id}/cancel`, { method: "POST" }),
  papers: (id: string, params: PapersQuery = {}) => {
    const q = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => v !== undefined && v !== "" && q.set(k, String(v)));
    return request<PapersPage>(`/sessions/${id}/papers?${q}`);
  },
  analysis: (paperId: string, sessionId?: string) =>
    request<Analysis>(`/papers/${paperId}/analysis${sessionId ? `?session_id=${sessionId}` : ""}`),
  synthesis: (id: string) => request<SynthesisResponse>(`/sessions/${id}/synthesis`),
  forecasts: (id: string) => request<ForecastsResponse>(`/sessions/${id}/forecasts`),
  report: (id: string) => request<Record<string, any>>(`/sessions/${id}/report`),
  pipeline: (id: string, steps: PipelineStep[], ingest_limit: number, fiches_limit: number) =>
    request<Job>(`/sessions/${id}/pipeline`, { method: "POST", body: JSON.stringify({ steps, ingest_limit, fiches_limit }) }),
  reportPdf: async (id: string) => (await send(`/sessions/${id}/report.pdf`)).blob(),
};
