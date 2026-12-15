import { lazy, Suspense, useState } from "react";
import { NavLink, Navigate, Route, Routes, useParams } from "react-router-dom";
import { api, clearToken, getToken, setToken } from "./api";
import { Loading } from "./components";
import { useApi } from "./useApi";

// Recharts est lourd : la page des graphiques n'est chargée que lorsqu'on l'ouvre.
const ForecastsPage = lazy(() => import("./pages/ForecastsPage"));
import PaperPage from "./pages/PaperPage";
import PapersPage from "./pages/PapersPage";
import PipelinePage from "./pages/PipelinePage";
import SearchPage from "./pages/SearchPage";
import SessionsPage from "./pages/SessionsPage";
import SynthesisPage from "./pages/SynthesisPage";

type Health = ReturnType<typeof useHealth>;

function useHealth() {
  return useApi(() => api.health(), []);
}

/** État de l'accès, à droite de la barre de navigation (une fois le jeton saisi). */
function TokenStatus({ health }: { health: Health }) {
  if (health.loading || health.error) return null;
  if (!health.data?.auth_required)
    return <span className="text-xs text-slate-500">Accès local · API {health.data?.version}</span>;
  if (!getToken()) return null;
  return (
    <span className="tokenbar flex items-center gap-3 text-sm">
      <span className="inline-flex items-center gap-1.5 rounded-full bg-brand-50 px-2.5 py-1 text-xs font-medium
        text-brand-700 ring-1 ring-brand-100 ring-inset" title="Jeton d'accès enregistré dans cet onglet">
        <span className="h-1.5 w-1.5 rounded-full bg-brand-500" /> Connecté
      </span>
      <button type="button" className="link text-xs"
              onClick={() => { clearToken(); location.reload(); }}>
        Changer de jeton
      </button>
    </span>
  );
}

/** Sous la barre : API injoignable, ou formulaire de saisie du jeton. */
function TokenBar({ health }: { health: Health }) {
  // Le champ reste vide une fois le jeton enregistré : sinon React l'écrirait dans l'attribut value du HTML.
  const [value, setValue] = useState("");
  if (health.loading) return null;
  if (health.error)
    return (
      <div className="tokenbar bad mt-4 rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-800 ring-1 ring-rose-200">
        API injoignable sur /api : lancez « docker compose up -d ».
      </div>
    );
  if (!health.data?.auth_required || getToken()) return null;
  return (
    <form
      className="tokenbar mt-4 flex flex-wrap items-end gap-3 rounded-2xl border border-brand-100 bg-brand-50 p-4"
      onSubmit={(e) => { e.preventDefault(); setToken(value); location.reload(); }}
    >
      <label className="flex min-w-64 flex-1 flex-col gap-1.5 text-sm font-medium text-slate-700">
        Jeton d'accès (SCIFORECAST_API_TOKEN, dans le fichier .env)
        <input type="password" value={value} onChange={(e) => setValue(e.target.value)} autoComplete="off" />
      </label>
      <button type="submit" disabled={!value.trim()}>Enregistrer</button>
      <span className="text-xs text-slate-500">Gardé dans cet onglet uniquement.</span>
    </form>
  );
}

function SessionLayout() {
  const { sessionId = "" } = useParams();
  const session = useApi(() => api.session(sessionId), [sessionId]);
  const s = session.data?.session;
  const tabs = [
    ["papers", "Articles"],
    ["synthesis", "Synthèse"],
    ["forecasts", "Tendances et prévision"],
    ["pipeline", "Traitements"],
  ];
  return (
    <>
      <div className="session-head card mt-6 flex flex-wrap items-start gap-4 p-5">
        <div className="min-w-0 flex-1">
          <p className="text-xs font-medium uppercase tracking-wider text-slate-400">Session</p>
          <h1 className="mt-1 truncate text-xl">{s?.filters?.query ?? sessionId}</h1>
          <p className="mt-1 text-sm text-slate-500">
            <code>{sessionId}</code>
            {s && <> · {s.stats?.retained} articles · {s.filters?.year_start}–{s.filters?.year_end}</>}
          </p>
        </div>
        <ReportButtons sessionId={sessionId} />
      </div>
      <nav className="tabs mt-6">
        {tabs.map(([path, label]) => (
          <NavLink key={path} to={`/sessions/${sessionId}/${path}`}>{label}</NavLink>
        ))}
      </nav>
      <div className="pt-6">
        <Routes>
          <Route path="papers" element={<PapersPage sessionId={sessionId} />} />
          <Route path="papers/:paperId" element={<PaperPage sessionId={sessionId} />} />
          <Route path="synthesis" element={<SynthesisPage sessionId={sessionId} />} />
          <Route path="forecasts" element={
            <Suspense fallback={<Loading what="Chargement des graphiques" />}><ForecastsPage sessionId={sessionId} /></Suspense>
          } />
          <Route path="pipeline" element={<PipelinePage sessionId={sessionId} retained={s?.stats?.retained} />} />
          <Route path="*" element={<Navigate to="papers" replace />} />
        </Routes>
      </div>
    </>
  );
}

// Le jeton ne peut pas être passé dans une URL (il finirait dans l'historique et les journaux) :
// les rapports sont téléchargés par fetch avec l'en-tête Authorization, puis enregistrés depuis un blob.
function download(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const a = Object.assign(document.createElement("a"), { href: url, download: filename });
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function ReportButtons({ sessionId }: { sessionId: string }) {
  const [busy, setBusy] = useState<"" | "pdf" | "json">("");
  const [error, setError] = useState("");
  const run = async (kind: "pdf" | "json") => {
    setBusy(kind);
    setError("");
    try {
      const blob = kind === "pdf"
        ? await api.reportPdf(sessionId)
        : new Blob([JSON.stringify(await api.report(sessionId), null, 2)], { type: "application/json" });
      download(blob, `rapport-${sessionId}.${kind}`);
    } catch (e) {
      setError(e instanceof Error ? e.message : "échec du téléchargement");
    } finally {
      setBusy("");
    }
  };
  return (
    <span className="report-buttons flex flex-wrap items-center gap-2">
      <button type="button" className="btn-accent" onClick={() => run("pdf")} disabled={busy !== ""}>
        {busy === "pdf" ? "Génération du PDF…" : "Rapport PDF"}
      </button>
      <button type="button" className="ghost" onClick={() => run("json")} disabled={busy !== ""}>
        Rapport (JSON)
      </button>
      {error && <span className="warn-text w-full text-sm">Rapport indisponible : {error}</span>}
    </span>
  );
}

export default function App() {
  const health = useHealth();
  return (
    <div className="app min-h-screen">
      <header className="sticky top-0 z-10 border-b border-slate-200 bg-white/90 backdrop-blur">
        <div className="mx-auto flex h-16 max-w-6xl items-center gap-6 px-4 sm:px-6">
          <NavLink to="/" className="brand flex shrink-0 items-center gap-2.5 hover:opacity-90">
            <img src="/logo-mark.png" alt="" width={44} height={44} className="h-11 w-11 object-contain" />
            <span className="leading-none">
              <span className="block text-lg font-bold tracking-tight">
                <span className="text-brand-700">Sci</span><span className="text-ink">Forecast</span>{" "}
                <span className="text-accent-600">AI</span>
              </span>
              <span className="mt-1 hidden text-[0.68rem] tracking-wide text-slate-500 md:block">
                Veille scientifique et prévision de tendances
              </span>
            </span>
          </NavLink>
          <nav className="flex h-full items-stretch gap-1 text-sm">
            {[["/", "Sessions"], ["/search", "Nouvelle recherche"]].map(([to, label]) => (
              <NavLink key={to} to={to} end
                className={({ isActive }) => `-mb-px flex items-center border-b-2 px-3 font-medium transition ${isActive
                  ? "border-brand-700 text-brand-700" : "border-transparent text-slate-600 hover:text-ink"}`}>
                {label}
              </NavLink>
            ))}
          </nav>
          <div className="ml-auto hidden sm:block"><TokenStatus health={health} /></div>
        </div>
      </header>
      <div className="mx-auto max-w-6xl px-4 pb-16 sm:px-6">
        <TokenBar health={health} />
        <main className="pt-2">
          <Routes>
            <Route path="/" element={<SessionsPage />} />
            <Route path="/search" element={<SearchPage />} />
            <Route path="/sessions/:sessionId/*" element={<SessionLayout />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </main>
        <footer className="mt-16 border-t border-slate-200 pt-6 text-xs text-slate-500">
          Le nombre d'articles qui soutiennent un point mesure l'attention qu'il reçoit dans le corpus, pas un consensus
          scientifique. Une « opinion » est un jugement d'auteurs, pas un résultat.
        </footer>
      </div>
    </div>
  );
}
