import { useEffect, useState } from "react";
import { api, ApiError, type Job, type PipelineStep } from "../api";
import { Badge, ErrorBox } from "../components";

const DONE = ["completed", "partial", "failed", "cancelled", "interrupted"];
const STEPS: [PipelineStep, string, string][] = [
  ["ingest", "Ingestion", "téléchargement des textes ouverts, extraction, découpage, index de recherche"],
  ["fiches", "Fiches", "une fiche par article, chaque affirmation vérifiée contre le texte (LLM gratuit Groq)"],
  ["synthesis", "Synthèse", "thèmes, points partagés, divergences, relus par un second modèle"],
  ["trends", "Tendances", "part du sujet dans sa discipline par année, prévision, mots-clés (OpenAlex, sans LLM)"],
];

export default function PipelinePage({ sessionId }: { sessionId: string }) {
  const [steps, setSteps] = useState<PipelineStep[]>(["ingest", "fiches", "synthesis", "trends"]);
  const [ingestLimit, setIngestLimit] = useState(40);
  const [fichesLimit, setFichesLimit] = useState(20);
  const [job, setJob] = useState<Job | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [sending, setSending] = useState(false);

  // Reprend un traitement en cours pour cette session (après rechargement de la page).
  useEffect(() => {
    api.session(sessionId).then((r) => {
      const last = r.jobs.filter((j) => j.kind === "pipeline").at(-1);
      if (last) setJob(last);
    }).catch(() => undefined);
  }, [sessionId]);

  useEffect(() => {
    if (!job || DONE.includes(job.status)) return;
    const t = setInterval(() => api.job(job.id).then(setJob).catch(() => undefined), 2000);
    return () => clearInterval(t);
  }, [job]);

  const running = job !== null && !DONE.includes(job.status);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setSending(true);
    try {
      setJob(await api.pipeline(sessionId, steps, ingestLimit, fichesLimit));
    } catch (err) {
      setError(err instanceof ApiError ? err : new ApiError(0, String(err)));
    } finally {
      setSending(false);
    }
  }

  return (
    <section>
      <h2>Traitements</h2>
      <p className="muted">
        Les étapes s'enchaînent dans l'ordre. Elles peuvent durer longtemps (quotas gratuits du LLM) ; l'annulation
        prend effet à la fin de l'étape en cours. Les sessions déjà auditées, comme la session pilote, sont figées.
        Les résultats produits ici ne sont pas audités.
      </p>
      <form className="form" onSubmit={submit}>
        <fieldset className="wide">
          <legend>Étapes</legend>
          {STEPS.map(([key, label, help]) => (
            <label key={key} className="check">
              <input type="checkbox" checked={steps.includes(key)}
                onChange={(e) => setSteps(e.target.checked ? [...steps, key] : steps.filter((s) => s !== key))} />
              <b>{label}</b> <span className="muted small">{help}</span>
            </label>
          ))}
        </fieldset>
        <label>Articles à ingérer (par rang)<input type="number" min={1} max={200} value={ingestLimit}
          onChange={(e) => setIngestLimit(Number(e.target.value))} /></label>
        <label>Fiches à générer<input type="number" min={1} max={20} value={fichesLimit}
          onChange={(e) => setFichesLimit(Number(e.target.value))} /></label>
        <div className="wide actions">
          {!steps.length && <span className="warn-text">Choisissez au moins une étape.</span>}
          <button type="submit" disabled={!steps.length || sending || running}>Lancer</button>
        </div>
      </form>
      {error && <ErrorBox error={error} />}
      {job && (
        <div className="box">
          <p>
            Traitement <code>{job.id.slice(0, 8)}</code> :{" "}
            <Badge tone={job.status === "completed" ? "good" : "warn"}>{job.status}</Badge>
            {running && !job.cancel_requested && (
              <button className="link" onClick={() => api.cancelJob(job.id).then(setJob)}>Annuler</button>
            )}
            {job.cancel_requested && running && <span className="muted small"> annulation demandée</span>}
          </p>
          <ul>{(job.progress ?? []).map((p, i) => <li key={i}>{p}</li>)}</ul>
          {job.errors.map((e) => <p key={e} className="warn-text">{e}</p>)}
        </div>
      )}
    </section>
  );
}
