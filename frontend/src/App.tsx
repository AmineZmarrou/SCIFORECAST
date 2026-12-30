import { lazy, Suspense, useEffect, useState } from "react";
import { NavLink, Navigate, Route, Routes, useMatch, useNavigate, useParams } from "react-router-dom";
import { api, ApiError, type SessionSummary, type User } from "./api";
import { Brand, Login } from "./Accounts";
import { ErrorBox, Loading } from "./components";
import {
  BookOpenIcon, DownloadIcon, FileTextIcon, UsersIcon, LayersIcon, MoonIcon,
  SearchIcon, SlidersIcon, SparklesIcon, SunIcon, TrendingUpIcon,
} from "./icons";
import AccountPage, { displayName, initials } from "./pages/AccountPage";
import ClientsPage from "./pages/ClientsPage";
import ReadingList from "./pages/ReadingList";
import { useTheme } from "./theme";
import { useApi } from "./useApi";

// Recharts est lourd : la page des graphiques n'est chargée que lorsqu'on l'ouvre.
const ForecastsPage = lazy(() => import("./pages/ForecastsPage"));
import PaperPage from "./pages/PaperPage";
import PapersPage from "./pages/PapersPage";
import { PipelineResults } from "./PipelineProgress";
import PipelinePage from "./pages/PipelinePage";
import SearchPage from "./pages/SearchPage";
import SessionsPage from "./pages/SessionsPage";
import SynthesisPage from "./pages/SynthesisPage";

import { Admin, useAdmin } from "./role";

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

function SessionLayout({ studies }: { studies: SessionSummary[] }) {
  const { sessionId = "", "*": page = "" } = useParams();
  const navigate = useNavigate();
  const admin = useAdmin();
  const session = useApi(() => api.session(sessionId), [sessionId]);
  const s = session.data?.session;
  const citationRanked = (s?.rules_version ?? 1) >= 2;
  const abstractOnly = true;
  if (session.loading) return <Loading />;
  if (session.error) return <ErrorBox error={session.error} />;
  return (
    <div className="page-enter">
      <div className="card mt-6 flex flex-wrap items-center gap-5 p-5">
        <label className="grid min-w-0 flex-1 basis-64 gap-2 text-xs font-semibold text-brand-700 dark:text-brand-300">
          Étude sélectionnée
          <select className="w-full min-w-0 truncate font-semibold sm:text-base" value={sessionId}
            onChange={e => navigate(`/sessions/${e.target.value}/${page.split("/")[0] || "papers"}`)}>
            {!studies.some(item => item.id === sessionId) && <option value={sessionId}>{s?.filters?.query ?? "Étude en cours"}</option>}
            {studies.map(item => <option key={item.id} value={item.id}>
              {admin ? item.query : item.query.replaceAll('"', "").replaceAll(" AND ", " et ").replaceAll(" OR ", " ou ")} · {new Date(item.started_at).toLocaleDateString("fr-FR")} · {item.retained} articles
            </option>)}
          </select>
        </label>
        {s && <div className="muted flex flex-col gap-1 text-sm">
          <span>Publications de {s.filters?.year_start}{s.filters?.year_start !== s.filters?.year_end && ` à ${s.filters?.year_end}`}</span>
          {admin && <code>{sessionId}</code>}
          {!!s.filters?.keywords?.length && <span>{s.filters.keywords.join(", ")}</span>}
        </div>}
        <ReportButtons sessionId={sessionId} />
      </div>
      <div className="pt-6">
        <PipelineResults sessionId={sessionId}>
          <Routes>
            <Route path="papers" element={admin ? <PapersPage sessionId={sessionId} abstractOnly={abstractOnly}
              citationRanked={citationRanked} /> : <ReadingList sessionId={sessionId} />} />
            <Route path="papers/:paperId" element={<PaperPage sessionId={sessionId} />} />
            <Route path="synthesis" element={<SynthesisPage sessionId={sessionId} />} />
            <Route path="forecasts" element={
              <Suspense fallback={<Loading what="Chargement des graphiques" />}><ForecastsPage sessionId={sessionId} /></Suspense>
            } />
            {admin && <Route path="pipeline" element={<PipelinePage sessionId={sessionId} retained={s?.stats?.retained} abstractOnly={abstractOnly}
              citationRanked={citationRanked} />} />}
            <Route path="*" element={<Navigate to={`/sessions/${sessionId}/papers`} replace />} />
          </Routes>
        </PipelineResults>
      </div>
    </div>
  );
}

function download(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const a = Object.assign(document.createElement("a"), { href: url, download: filename });
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function ReportButtons({ sessionId }: { sessionId: string }) {
  const admin = useAdmin();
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
      setError(!admin ? "Réessayez dans quelques instants." : e instanceof Error ? e.message : "échec du téléchargement");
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
      {admin && <button type="button" className="ghost" onClick={() => run("json")} disabled={busy !== ""}>
        <DownloadIcon size={15} />
        Rapport (JSON)
      </button>}
      {error && <span className="warn-text w-full text-sm">Rapport indisponible : {error}</span>}
    </span>
  );
}

function Workspace({ user, logout, updateUser }: {
  user: User; logout: (notice?: string) => void; updateUser: (user: User) => void;
}) {
  const admin = user.role === "admin";
  const match = useMatch("/sessions/:sessionId/*");
  const id = match?.params.sessionId;
  const sessions = useApi(api.sessions, [id]);
  const studies = sessions.data ?? [];
  const [lastStudy, setLastStudy] = useState(id);
  useEffect(() => { if (id) setLastStudy(id); }, [id]);
  const active = id ?? studies.find(study => study.id === lastStudy)?.id ?? studies[0]?.id;
  const base = active ? "/sessions/" + active : "";
  const pages = [
    ...(admin ? [{ to: "/", label: "Études", Icon: LayersIcon }] : []),
    ...[
      { path: "papers", label: "Fiches", Icon: BookOpenIcon },
      { path: "synthesis", label: "Synthèse", Icon: SparklesIcon },
      { path: "forecasts", label: "Tendances et prévisions", Icon: TrendingUpIcon },
      ...(admin ? [{ path: "pipeline", label: "Traitements", Icon: SlidersIcon }] : []),
    ].map(({path, ...item}) => ({ ...item, to: base + "/" + path })),
    ...(admin ? [
      { to: "/search", label: "Nouvelle recherche", Icon: SearchIcon },
      { to: "/clients", label: "Gestion des clients", Icon: UsersIcon },
    ] : []),
  ];
  const [error, setError] = useState("");
  return <Admin.Provider value={admin}>
    <header className="sticky top-0 z-20 border-b border-slate-200 bg-white dark:border-[#1e2f29] dark:bg-panel-dark">
      <div className="mx-auto max-w-6xl px-3 sm:px-6">
        <div className="flex min-h-16 items-center gap-2">
          <NavLink to="/" className="mr-auto flex shrink-0 max-[405px]:[&_img]:hidden"><Brand /></NavLink>
          <NavLink to="/account" aria-label="Mon compte" title="Mon compte" className="flex min-w-0 items-center gap-2 text-right text-xs sm:mr-2">
            <span className="hidden min-w-0 sm:block">
              <span className="block truncate font-medium">{displayName(user)}</span>
              <span className="muted">{admin ? "Administrateur" : "Client"}</span>
            </span>
            <span className="grid size-8 shrink-0 place-items-center rounded-full bg-brand-100 font-semibold text-brand-700">{initials(user)}</span>
          </NavLink>
          <ThemeToggle />
          <button className="ghost px-2 text-xs sm:px-4 sm:text-sm" onClick={async () => {
            try { await api.logout(); logout(); }
            catch { setError("Déconnexion impossible. Réessayez."); }
          }}>Déconnexion</button>
        </div>
        {error && <p role="alert" className="warn-text">{error}</p>}
        <nav className="tabs border-none" aria-label="Navigation principale">
          {pages.map(({to, label, Icon}) => <NavLink key={to} to={to} end={to === "/"}>
            <Icon size={16} className="hidden sm:block" />{label}
          </NavLink>)}
        </nav>
      </div>
    </header>
    <main className="mx-auto max-w-6xl px-4 pb-16 sm:px-6">
      <Routes>
        {admin && <>
          <Route path="/" element={<SessionsPage />} />
          <Route path="/search" element={<SearchPage />} />
          <Route path="/clients" element={<ClientsPage />} />
        </>}
        <Route path="/account" element={<AccountPage user={user} done={logout} updateUser={updateUser} />} />
        <Route path="/sessions/:sessionId/*" element={<SessionLayout key={id} studies={studies} />} />
        <Route path="*" element={sessions.loading ? <Loading /> : sessions.error ? <ErrorBox error={sessions.error} /> :
          active ? <Navigate replace to={base + "/papers"} /> :
          <div className="card mt-8"><h1>Aucune étude disponible</h1>
            <p className="muted mt-2">{admin ? "Créez une recherche pour commencer." : "Vos études apparaîtront ici dès leur mise à disposition."}</p>
          </div>} />
      </Routes>
    </main>
  </Admin.Provider>;
}

export default function App() {
  const navigate = useNavigate();
  const [user, setUser] = useState<User | null>();
  const [notice, setNotice] = useState("");
  const [failure, setFailure] = useState(false);
  useEffect(() => {
    let alive = true;
    sessionStorage.removeItem("sciforecast-token");
    const refresh = () => {
      api.me().then(u => { if (alive) { setFailure(false); setUser(u); } })
        .catch(e => {
          if (!alive) return;
          if (e instanceof ApiError && e.status === 401) { setFailure(false); setUser(null); }
          else setFailure(true);
        });
    };
    const expired = () => setUser(null);
    const storage = (e: StorageEvent) => { if (e.key === "sf-account") refresh(); };
    refresh();
    window.addEventListener("signed-out", expired);
    window.addEventListener("storage", storage);
    window.addEventListener("focus", refresh);
    return () => {
      alive = false;
      window.removeEventListener("signed-out", expired);
      window.removeEventListener("storage", storage);
      window.removeEventListener("focus", refresh);
    };
  }, []);
  const change = (account: User | null) => {
    setUser(account);
    localStorage.setItem("sf-account", String(Date.now()));
    if (!account) navigate("/", { replace: true });
  };
  if (failure) return <main className="mx-auto max-w-md p-8">Service indisponible. <button onClick={() => location.reload()}>Réessayer</button></main>;
  if (user === undefined) return <Loading />;
  return user ? <Workspace key={user.email} user={user} updateUser={change}
    logout={text => { setNotice(text ?? ""); change(null); }} /> :
    <Login notice={notice} connected={account => { setNotice(""); change(account); }} />;
}
