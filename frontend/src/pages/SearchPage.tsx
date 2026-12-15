import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, ApiError, type Job, type SearchFilters } from "../api";
import { Badge, ErrorBox } from "../components";

const TYPES = ["article", "preprint", "review"];
const DONE = ["completed", "partial", "failed", "cancelled", "interrupted"];

export default function SearchPage() {
  const [f, setF] = useState<SearchFilters>({
    query: '"explainable artificial intelligence" OR "explainable AI"', year_start: 2017, year_end: 2025,
    types: [...TYPES], languages: ["en"], access: "all", min_citations: null, max_results: 100,
  });
  const [error, setError] = useState<ApiError | null>(null);
  const [job, setJob] = useState<Job | null>(null);
  const [sending, setSending] = useState(false);

  useEffect(() => {
    if (!job || DONE.includes(job.status)) return;
    const t = setInterval(() => api.job(job.id).then(setJob).catch(() => undefined), 1500);
    return () => clearInterval(t);
  }, [job]);

  const set = <K extends keyof SearchFilters>(k: K, v: SearchFilters[K]) => setF({ ...f, [k]: v });
  const invalid =
    f.query.trim().length < 2 ? "Saisissez une requête."
      : /[,|]/.test(f.query) ? "La requête ne doit contenir ni virgule ni « | »."
        : f.year_start > f.year_end ? "L'année de début doit précéder l'année de fin."
          : !f.types.length ? "Choisissez au moins un type de publication." : "";

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setSending(true);
    try {
      setJob(await api.createSession(f));
    } catch (err) {
      setError(err instanceof ApiError ? err : new ApiError(0, String(err)));
    } finally {
      setSending(false);
    }
  }

  return (
    <section className="mt-6 space-y-4">
      <h1>Nouvelle recherche</h1>
      <p className="muted text-sm">
        Collecte OpenAlex (F01 à F05) : filtres stricts, dédoublonnage, statut d'accès, provenance. L'analyse des
        textes, les fiches et la synthèse se lancent ensuite depuis l'onglet « Traitements » de la session.
      </p>
      <form className="form" onSubmit={submit}>
        <label className="wide">
          Requête (titre et résumé ; guillemets pour une expression exacte, OR pour des variantes)
          <input value={f.query} onChange={(e) => set("query", e.target.value)} maxLength={500} />
        </label>
        <label>Année de début<input type="number" value={f.year_start} min={1900} max={2100}
          onChange={(e) => set("year_start", Number(e.target.value))} /></label>
        <label>Année de fin<input type="number" value={f.year_end} min={1900} max={2100}
          onChange={(e) => set("year_end", Number(e.target.value))} /></label>
        <label>Accès
          <select value={f.access} onChange={(e) => set("access", e.target.value as SearchFilters["access"])}>
            <option value="all">Tous</option><option value="open">Accès ouvert</option>
            <option value="abstract">Avec résumé</option>
          </select>
        </label>
        <label>Articles maximum<input type="number" value={f.max_results} min={1} max={200}
          onChange={(e) => set("max_results", Number(e.target.value))} /></label>
        <label>Citations minimum (facultatif)<input type="number" min={0} value={f.min_citations ?? ""}
          onChange={(e) => set("min_citations", e.target.value === "" ? null : Number(e.target.value))} /></label>
        <fieldset>
          <legend>Types</legend>
          {TYPES.map((t) => (
            <label key={t} className="check">
              <input type="checkbox" checked={f.types.includes(t)}
                onChange={(e) => set("types", e.target.checked ? [...f.types, t] : f.types.filter((x) => x !== t))} />
              {t}
            </label>
          ))}
        </fieldset>
        <div className="wide actions">
          {invalid && <span className="warn-text">{invalid}</span>}
          <button type="submit" className="btn-accent" disabled={Boolean(invalid) || sending || (job !== null && !DONE.includes(job.status))}>
            Lancer la collecte
          </button>
        </div>
      </form>
      {error && <ErrorBox error={error} />}
      {job && (
        <div className="box">
          <p>
            Traitement <code>{job.id.slice(0, 8)}</code> : <Badge tone={job.status === "completed" ? "good" : "warn"}>{job.status}</Badge>
            {!DONE.includes(job.status) && (
              <button className="link" onClick={() => api.cancelJob(job.id).then(setJob)}>Annuler</button>
            )}
          </p>
          {job.errors.map((e) => <p key={e} className="warn-text">{e}</p>)}
          {DONE.includes(job.status) && job.session_id && job.status !== "failed" && (
            <p><Link to={`/sessions/${job.session_id}/papers`}>Voir les articles de la session</Link></p>
          )}
        </div>
      )}
    </section>
  );
}
