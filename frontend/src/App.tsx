import { lazy, Suspense, useState } from "react";
import { NavLink, Navigate, Route, Routes, useParams } from "react-router-dom";
import { api, clearToken, getToken, setToken } from "./api";
import { Loading } from "./components";
import { useApi } from "./useApi";

// Recharts est lourd : la page des graphiques n'est chargée que lorsqu'on l'ouvre.
const ForecastsPage = lazy(() => import("./pages/ForecastsPage"));
import PaperPage from "./pages/PaperPage";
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
  ];
  return (
    <>
      <div className="session-head">
        <span className="muted">Session</span> <code>{sessionId}</code>
        <a className="link" href={`/api/sessions/${sessionId}/report`} target="_blank" rel="noreferrer"
           onClick={(e) => { if (getToken()) { e.preventDefault(); openReport(sessionId); } }}>
          Rapport (JSON)
        </a>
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
        <Route path="*" element={<Navigate to="papers" replace />} />
      </Routes>
    </>
  );
}

async function openReport(sessionId: string) {
  // Le jeton ne peut pas être passé dans une URL (il finirait dans l'historique) : on télécharge le JSON.
  const data = await api.report(sessionId);
  const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }));
  const a = Object.assign(document.createElement("a"), { href: url, download: `rapport-${sessionId}.json` });
  a.click();
  URL.revokeObjectURL(url);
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
