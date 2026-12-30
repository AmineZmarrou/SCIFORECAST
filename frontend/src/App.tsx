import { lazy, Suspense, useState } from "react";
import { NavLink, Navigate, Route, Routes, useParams } from "react-router-dom";
import { api, clearToken, getToken, setToken } from "./api";
import { Loading } from "./components";
import {
  BookOpenIcon,
  CalendarIcon,
  DownloadIcon,
  FileTextIcon,
  InfoIcon,
  KeyRoundIcon,
  LayersIcon,
  MoonIcon,
  SearchIcon,
  SlidersIcon,
  SparklesIcon,
  SunIcon,
  TrendingUpIcon,
  AlertTriangleIcon,
} from "./icons";
import { useTheme } from "./theme";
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

/** Bouton de bascule clair / sombre. */
function ThemeToggle() {
  const { isDark, toggleTheme } = useTheme();
  const label = isDark ? "Passer en mode clair" : "Passer en mode sombre";
  return (
    <button
      type="button"
      onClick={toggleTheme}
      className="theme-toggle"
      title={label}
      aria-label={label}
      aria-pressed={isDark}
    >
      {isDark ? <SunIcon size={17} /> : <MoonIcon size={17} />}
    </button>
  );
}

/** État de l'accès, à droite de la barre de navigation (une fois le jeton saisi). */
function TokenStatus({ health }: { health: Health }) {
  if (health.loading || health.error) return null;
  if (!health.data?.auth_required)
    return (
      <span className="inline-flex items-center gap-1.5 rounded-full bg-slate-100 px-2.5 py-1 text-xs font-medium text-slate-600 dark:bg-[#16231e] dark:text-[#9cb6ad]">
        <span className="h-1.5 w-1.5 rounded-full bg-brand-500 dark:bg-brand-400" />
        Local · v{health.data?.version}
      </span>
    );
  if (!getToken()) return null;
  return (
    <span className="tokenbar flex items-center gap-2.5 text-sm">
      <span
        className="inline-flex items-center gap-1.5 rounded-full bg-brand-50 px-2.5 py-1 text-xs font-medium
          text-brand-700 ring-1 ring-brand-200/80 ring-inset dark:bg-brand-500/15 dark:text-brand-300 dark:ring-brand-400/30"
        title="Jeton d'accès enregistré dans cet onglet"
      >
        <span className="h-1.5 w-1.5 rounded-full bg-brand-500 dark:bg-brand-400" /> Connecté
      </span>
      <button
        type="button"
        className="link text-xs"
        onClick={() => { clearToken(); location.reload(); }}
      >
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
      <div className="tokenbar bad mt-4 flex items-center gap-2.5 rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-800 ring-1 ring-rose-200 dark:bg-rose-950/35 dark:text-rose-200 dark:ring-rose-500/30">
        <AlertTriangleIcon size={17} className="text-rose-600 dark:text-rose-400" />
        <span>API injoignable sur /api : lancez « docker compose up -d ».</span>
      </div>
    );
  if (!health.data?.auth_required || getToken()) return null;
  return (
    <form
      className="tokenbar mt-4 flex flex-wrap items-end gap-3 rounded-2xl border border-brand-200/80 bg-brand-50/90 p-4 shadow-xs dark:border-brand-400/25 dark:bg-brand-500/10"
      onSubmit={(e) => { e.preventDefault(); setToken(value); location.reload(); }}
    >
      <label className="flex min-w-64 flex-1 flex-col gap-1.5 text-sm font-medium text-brand-800 dark:text-brand-200">
        <span className="inline-flex items-center gap-1.5">
          <KeyRoundIcon size={15} />
          Jeton d'accès (SCIFORECAST_API_TOKEN, dans le fichier .env)
        </span>
        <input type="password" value={value} onChange={(e) => setValue(e.target.value)} autoComplete="off" />
      </label>
      <button type="submit" disabled={!value.trim()}>Enregistrer</button>
      <span className="text-xs text-slate-600 dark:text-[#8ea59d]">Gardé dans cet onglet uniquement.</span>
    </form>
  );
}

function SessionLayout() {
  const { sessionId = "" } = useParams();
  const session = useApi(() => api.session(sessionId), [sessionId]);
  const s = session.data?.session;
  // Règles version 2 : résumé et citations obligatoires, rang = classement par citations.
  const citationRanked = (s?.rules_version ?? 1) >= 2;
  const abstractOnly = true;
  const tabs = [
    { path: "papers", label: "Articles", Icon: BookOpenIcon },
    { path: "synthesis", label: "Synthèse", Icon: SparklesIcon },
    { path: "forecasts", label: "Tendances et prévision", Icon: TrendingUpIcon },
    { path: "pipeline", label: "Traitements", Icon: SlidersIcon },
  ];
  return (
    <div className="page-enter">
      <div className="session-head card relative mt-6 overflow-hidden p-5 sm:p-6">
        <div className="brand-accent-bar absolute inset-x-0 top-0 h-1" aria-hidden="true" />
        <div className="flex flex-wrap items-start gap-4 pt-1">
          <div className="min-w-0 flex-1">
            <p className="inline-flex items-center gap-1.5 text-[0.7rem] font-semibold uppercase tracking-wider text-brand-700 dark:text-brand-300">
              <LayersIcon size={13} /> Session d'analyse
            </p>
            <h1 className="mt-1.5 truncate text-xl sm:text-2xl">{s?.filters?.query ?? sessionId}</h1>
            <div className="mt-2.5 flex flex-wrap items-center gap-2 text-xs text-slate-500 dark:text-[#8ea59d]">
              <code className="ref">{sessionId}</code>
              {s && (
                <>
                  <span className="badge brand">
                    <BookOpenIcon size={12} /> {s.stats?.retained} articles
                  </span>
                  <span className="badge">
                    <CalendarIcon size={12} /> {s.filters?.year_start}–{s.filters?.year_end}
                  </span>
                  {citationRanked && <span className="badge">Résumés · plus cités d'abord</span>}
                  {!citationRanked && abstractOnly && <span className="badge">Résumés seulement</span>}
                  {s.filters?.keywords?.length > 0 && (
                    <span className="badge">Mots-clés : {s.filters.keywords.join(", ")}</span>
                  )}
                </>
              )}
            </div>
          </div>
          <ReportButtons sessionId={sessionId} />
        </div>
      </div>
      <nav className="tabs mt-6">
        {tabs.map(({ path, label, Icon }) => (
          <NavLink key={path} to={`/sessions/${sessionId}/${path}`}>
            <Icon size={15} />
            <span>{label}</span>
          </NavLink>
        ))}
      </nav>
      <div className="pt-6">
        <Routes>
          <Route path="papers" element={<PapersPage sessionId={sessionId} abstractOnly={abstractOnly}
            citationRanked={citationRanked} />} />
          <Route path="papers/:paperId" element={<PaperPage sessionId={sessionId} />} />
          <Route path="synthesis" element={<SynthesisPage sessionId={sessionId} />} />
          <Route path="forecasts" element={
            <Suspense fallback={<Loading what="Chargement des graphiques" />}><ForecastsPage sessionId={sessionId} /></Suspense>
          } />
          <Route path="pipeline" element={<PipelinePage sessionId={sessionId} retained={s?.stats?.retained} abstractOnly={abstractOnly}
            citationRanked={citationRanked} />} />
          <Route path="*" element={<Navigate to="papers" replace />} />
        </Routes>
      </div>
    </div>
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
        <FileTextIcon size={15} />
        {busy === "pdf" ? "Génération du PDF…" : "Rapport PDF"}
      </button>
      <button type="button" className="ghost" onClick={() => run("json")} disabled={busy !== ""}>
        <DownloadIcon size={15} />
        Rapport (JSON)
      </button>
      {error && <span className="warn-text w-full text-sm">Rapport indisponible : {error}</span>}
    </span>
  );
}

export default function App() {
  const health = useHealth();
  const navItems = [
    { to: "/", label: "Sessions", Icon: LayersIcon },
    { to: "/search", label: "Nouvelle recherche", Icon: SearchIcon },
  ];
  return (
    <div className="app flex min-h-screen flex-col">
      <header className="sticky top-0 z-20 border-b border-slate-200/80 bg-white/80 backdrop-blur-xl transition-colors dark:border-[#1e2f29] dark:bg-[#0d1613]/82">
        <div className="mx-auto flex h-16 max-w-6xl items-center gap-4 px-4 sm:gap-6 sm:px-6">
          <NavLink to="/" className="brand flex shrink-0 items-center gap-2.5 hover:opacity-90">
            <img
              src="/logo-mark.png"
              alt=""
              width={40}
              height={40}
              className="h-10 w-10 object-contain dark:drop-shadow-[0_2px_10px_rgba(69,177,136,0.28)]"
            />
            <span className="leading-none">
              <span className="block text-lg font-bold tracking-tight">
                <span className="text-brand-700 dark:text-brand-400">Sci</span>
                <span className="text-ink dark:text-ink-dark">Forecast</span>{" "}
                <span className="text-accent-600 dark:text-accent-400">AI</span>
              </span>
              <span className="mt-1 hidden text-[0.67rem] tracking-wide text-slate-500 dark:text-[#8ea59d] md:block">
                Veille scientifique et prévision de tendances
              </span>
            </span>
          </NavLink>
          <nav className="flex h-full items-stretch gap-1 text-sm">
            {navItems.map(({ to, label, Icon }) => (
              <NavLink
                key={to}
                to={to}
                end
                className={({ isActive }) =>
                  `-mb-px flex items-center gap-1.5 border-b-2 px-3 font-medium transition ${
                    isActive
                      ? "border-brand-700 text-brand-700 dark:border-brand-400 dark:text-brand-300"
                      : "border-transparent text-slate-600 hover:text-ink dark:text-[#8ea59d] dark:hover:text-ink-dark"
                  }`
                }
              >
                <Icon size={15} className="hidden sm:inline-block" />
                <span className="whitespace-nowrap">{label}</span>
              </NavLink>
            ))}
          </nav>
          <div className="ml-auto flex items-center gap-2.5 sm:gap-3">
            <div className="hidden sm:block"><TokenStatus health={health} /></div>
            <ThemeToggle />
          </div>
        </div>
      </header>
      <div className="mx-auto w-full max-w-6xl flex-1 px-4 pb-16 sm:px-6">
        <TokenBar health={health} />
        <main className="pt-2">
          <Routes>
            <Route path="/" element={<SessionsPage />} />
            <Route path="/search" element={<SearchPage />} />
            <Route path="/sessions/:sessionId/*" element={<SessionLayout />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </main>
      </div>
      <footer className="border-t border-slate-200/80 bg-white/40 dark:border-[#1e2f29] dark:bg-[#0d1613]/50">
        <div className="mx-auto flex max-w-6xl items-start gap-2.5 px-4 py-6 text-xs text-slate-500 dark:text-[#7f978f] sm:px-6">
          <InfoIcon size={15} className="mt-0.5 text-brand-600/70 dark:text-brand-400/70" />
          <p>
            Le nombre d'articles qui soutiennent un point mesure l'attention qu'il reçoit dans le corpus, pas un consensus
            scientifique. Une « opinion » est un jugement d'auteurs, pas un résultat.
          </p>
        </div>
      </footer>
    </div>
  );
}
