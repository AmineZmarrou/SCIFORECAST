import { useEffect, useState } from "react";
import { api, ApiError, type Job, type PipelineStep } from "../api";
import { Badge, ErrorBox } from "../components";

const DONE = ["completed", "partial", "failed", "cancelled", "interrupted"];
const MAX_FICHES = 20;     // par traitement (quotas gratuits du LLM) ; relancer pour en ajouter d'autres
const MAX_INGEST_API = 200; // plafond de l'API
const STEPS: [PipelineStep, string, string][] = [
  ["ingest", "Ingestion", "téléchargement des textes ouverts, extraction, découpage, index de recherche"],
  ["fiches", "Fiches", "une fiche par article, chaque affirmation vérifiée contre le texte (LLM gratuit Groq)"],
  ["synthesis", "Synthèse", "thèmes, points partagés, divergences, relus par un second modèle"],
  ["trends", "Tendances", "part du sujet dans sa discipline par année, prévision, mots-clés (OpenAlex, sans LLM)"],
];

export default function PipelinePage({ sessionId, retained }: { sessionId: string; retained?: number }) {
  // L'ingestion porte sur les articles de la session : son maximum est le nombre d'articles collectés.
  const maxIngest = Math.max(1, Math.min(retained ?? MAX_INGEST_API, MAX_INGEST_API));
  const [steps, setSteps] = useState<PipelineStep[]>(["ingest", "fiches", "synthesis", "trends"]);
  const [ingestLimit, setIngestLimit] = useState(40);
  const [fichesLimit, setFichesLimit] = useState(MAX_FICHES);
  const [job, setJob] = useState<Job | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [sending, setSending] = useState(false);

  useEffect(() => { if (retained) setIngestLimit((v) => Math.min(Math.max(v, 1), maxIngest)); }, [retained, maxIngest]);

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
  const clamp = (v: number, max: number) => Math.min(Math.max(Math.round(v) || 1, 1), max);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setSending(true);
    try {
      setJob(await api.pipeline(sessionId, steps, clamp(ingestLimit, maxIngest), clamp(fichesLimit, MAX_FICHES)));
    } catch (err) {
      setError(err instanceof ApiError ? err : new ApiError(0, String(err)));
    } finally {
      setSending(false);
    }
  }

  return (
    <section className="space-y-4">
      <div>
        <h2 className="mt-0">Traitements</h2>
        <p className="text-sm text-slate-500">
          Les étapes s'enchaînent dans l'ordre et peuvent durer longtemps (quotas gratuits du LLM). L'annulation
          prend effet à la fin de l'étape en cours. Les sessions déjà auditées sont figées ; les résultats produits
          ici ne sont pas audités.
        </p>
      </div>
      <form className="form" onSubmit={submit}>
        <fieldset className="wide grid gap-3 sm:grid-cols-2">
          <legend>Étapes</legend>
          {STEPS.map(([key, label, help]) => (
            <label key={key} className={`check items-start rounded-xl border p-3 transition ${steps.includes(key)
              ? "border-brand-200 bg-brand-50" : "border-slate-200"}`}>
              <input type="checkbox" className="mt-1" checked={steps.includes(key)}
                onChange={(e) => setSteps(e.target.checked ? [...steps, key] : steps.filter((s) => s !== key))} />
              <span><b className="text-ink">{label}</b><br /><span className="text-xs text-slate-500">{help}</span></span>
            </label>
          ))}
        </fieldset>
        <label>Articles à ingérer (par ordre de pertinence)
          <input type="number" min={1} max={maxIngest} value={ingestLimit}
            onChange={(e) => setIngestLimit(Number(e.target.value))} onBlur={() => setIngestLimit(clamp(ingestLimit, maxIngest))} />
          <span className="text-xs font-normal text-slate-500">
            Maximum {maxIngest} : {retained ? `les ${retained} articles de la session` : "plafond de l'API"}.
            Ceux déjà ingérés ne sont pas refaits.
          </span>
        </label>
        <label>Fiches à générer
          <input type="number" min={1} max={MAX_FICHES} value={fichesLimit}
            onChange={(e) => setFichesLimit(Number(e.target.value))} onBlur={() => setFichesLimit(clamp(fichesLimit, MAX_FICHES))} />
          <span className="text-xs font-normal text-slate-500">
            Maximum {MAX_FICHES} par traitement (quotas gratuits) ; relancez pour en ajouter. Les fiches déjà faites
            sont gardées.
          </span>
        </label>
        <div className="wide actions">
          {!steps.length && <span className="warn-text text-sm">Choisissez au moins une étape.</span>}
          <button type="submit" className="btn-accent" disabled={!steps.length || sending || running}>Lancer</button>
        </div>
      </form>
      {error && <ErrorBox error={error} />}
      {job && (
        <div className="card">
          <p className="flex flex-wrap items-center gap-2">
            Traitement <code>{job.id.slice(0, 8)}</code>
            <Badge tone={job.status === "completed" ? "good" : running ? "warn" : "bad"}>{job.status}</Badge>
            {running && !job.cancel_requested && (
              <button className="link" onClick={() => api.cancelJob(job.id).then(setJob)}>Annuler</button>
            )}
            {job.cancel_requested && running && <span className="text-sm text-slate-500">annulation demandée</span>}
          </p>
          <ol className="mt-3 list-decimal space-y-1 pl-5 text-sm">
            {(job.progress ?? []).map((p, i) => <li key={i}>{p}</li>)}
          </ol>
          {job.errors.map((e) => <p key={e} className="warn-text mt-2 text-sm">{e}</p>)}
        </div>
      )}
    </section>
  );
}
