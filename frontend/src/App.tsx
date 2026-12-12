import { lazy, Suspense, useState } from "react";
import { NavLink, Navigate, Route, Routes, useParams } from "react-router-dom";
import { api, clearToken, getToken, setToken } from "./api";
import { Loading } from "./components";
import { useApi } from "./useApi";

// Recharts est lourd : la page des graphiques n'est chargée que lorsqu'on l'ouvre.
const ForecastsPage = lazy(() => import("./pages/ForecastsPage"));
import PaperPage from "./pages/PaperPage";
import PipelinePage from "./pages/PipelinePage";
import PapersPage from "./pages/PapersPage";
import SearchPage from "./pages/SearchPage";
import SessionsPage from "./pages/SessionsPage";
import SynthesisPage from "./pages/SynthesisPage";

function TokenBar() {
  const health = useApi(() => api.health(), []);
  // Le champ reste vide une fois le jeton enregistré : sinon React l'écrirait dans l'attribut value du HTML.
  const [value, setValue] = useState("");
  const [saved, setSaved] = useState(Boolean(getToken()));
  if (health.loading) return null;
  if (health.error) return <div className="tokenbar bad">API injoignable sur /api : lancez « docker compose up -d ».</div>;
  if (!health.data?.auth_required) return <div className="tokenbar">API {health.data?.version} · accès local sans jeton</div>;
  return (
    <form
      className="tokenbar"
      onSubmit={(e) => {
        e.preventDefault();
        setToken(value);
        setSaved(true);
        location.reload();
      }}
    >
      <label>
        Jeton d'accès (SCIFORECAST_API_TOKEN){saved && " : enregistré"}
        <input type="password" value={value} onChange={(e) => setValue(e.target.value)} autoComplete="off"
               placeholder={saved ? "•••••• (saisir pour remplacer)" : ""} />
      </label>
      <button type="submit" disabled={!value.trim()}>Enregistrer</button>
      {saved && (
        <button type="button" className="link" onClick={() => { clearToken(); setValue(""); setSaved(false); location.reload(); }}>
          Effacer
        </button>
      )}
      <span className="muted small">Gardé dans cet onglet uniquement.</span>
    </form>
  );
}

function SessionLayout() {
  const { sessionId = "" } = useParams();
  const tabs = [
    ["papers", "Articles"],
    ["synthesis", "Synthèse"],
    ["forecasts", "Tendances et prévision"],
    ["pipeline", "Traitements"],
  ];
  return (
    <>
      <div className="session-head">
        <span className="muted">Session</span> <code>{sessionId}</code>
        <ReportButtons sessionId={sessionId} />
      </div>
      <nav className="tabs">
        {tabs.map(([path, label]) => (
          <NavLink key={path} to={`/sessions/${sessionId}/${path}`}>{label}</NavLink>
        ))}
      </nav>
      <Routes>
        <Route path="papers" element={<PapersPage sessionId={sessionId} />} />
        <Route path="papers/:paperId" element={<PaperPage sessionId={sessionId} />} />
        <Route path="synthesis" element={<SynthesisPage sessionId={sessionId} />} />
        <Route path="forecasts" element={
          <Suspense fallback={<Loading what="Chargement des graphiques" />}><ForecastsPage sessionId={sessionId} /></Suspense>
        } />
        <Route path="pipeline" element={<PipelinePage sessionId={sessionId} />} />
        <Route path="*" element={<Navigate to="papers" replace />} />
      </Routes>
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
    <span className="report-buttons">
      <button type="button" onClick={() => run("pdf")} disabled={busy !== ""}>
        {busy === "pdf" ? "Génération du PDF…" : "Rapport PDF"}
      </button>
      <button type="button" className="link" onClick={() => run("json")} disabled={busy !== ""}>
        Rapport (JSON)
      </button>
      {error && <span className="warn-text small">Rapport indisponible : {error}</span>}
    </span>
  );
}

export default function App() {
  return (
    <div className="app">
      <header>
        <NavLink to="/" className="brand">SciForecast AI</NavLink>
        <nav>
          <NavLink to="/" end>Sessions</NavLink>
          <NavLink to="/search">Nouvelle recherche</NavLink>
        </nav>
      </header>
      <TokenBar />
      <main>
        <Routes>
          <Route path="/" element={<SessionsPage />} />
          <Route path="/search" element={<SearchPage />} />
          <Route path="/sessions/:sessionId/*" element={<SessionLayout />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </main>
      <footer className="muted small">
        Le nombre d'articles qui soutiennent un point mesure l'attention qu'il reçoit dans le corpus, pas un consensus
        scientifique. Une « opinion » est un jugement d'auteurs, pas un résultat.
      </footer>
    </div>
  );
}
