import { useEffect, useState } from "react";
import { api, ApiError, type PipelineStep } from "../api";
import { PipelineProgress, useLaunchPipeline, usePipelineJob } from "../PipelineProgress";
import { ErrorBox } from "../components";
import { Link } from "react-router-dom";
import { AlertTriangleIcon, ArrowRightIcon, SlidersIcon } from "../icons";
import { QUOTA_PER_DAY, estimateRequests } from "../quota";

const MAX_FICHES = 20;     // par traitement (quotas gratuits du LLM) ; relancer pour en ajouter d'autres
const MAX_INGEST_API = 500; // plafond de l'API
const STEPS: [PipelineStep, string, string][] = [
  ["ingest", "Ingestion", "découpage et indexation des résumés uniquement"],
  ["fiches", "Fiches", "une fiche par article, chaque affirmation vérifiée contre le texte (LLM gratuit Groq)"],
  ["trends", "Tendances", "part du sujet dans sa discipline par année, prévision, mots-clés (OpenAlex, sans LLM)"],
];

export default function PipelinePage({ sessionId, retained, abstractOnly = true, citationRanked = false }:
  { sessionId: string; retained?: number; abstractOnly?: boolean; citationRanked?: boolean }) {
  // L'ingestion porte sur les articles de la session : son maximum est le nombre d'articles collectés.
  const maxIngest = Math.max(1, Math.min(retained ?? MAX_INGEST_API, MAX_INGEST_API));
  // La synthèse ne se lance plus ici : elle porte sur les articles choisis dans l'onglet « Fiches ».
  const [steps, setSteps] = useState<PipelineStep[]>(["ingest", "fiches", "trends"]);
  const [ingestLimit, setIngestLimit] = useState(40);
  const [ingestTouched, setIngestTouched] = useState(false);
  const [withFiche, setWithFiche] = useState<number | null>(null);
  const [fichesLimit, setFichesLimit] = useState(MAX_FICHES);
  const tracker = usePipelineJob(null);
  const { job, setJob, running } = tracker;
  const launch = useLaunchPipeline(sessionId);
  const [error, setError] = useState<ApiError | null>(null);
  const [sending, setSending] = useState(false);

  // Résumés seulement : ingérer toute la session est rapide et sans quota ; sinon 40 (PDF à télécharger).
  useEffect(() => {
    if (retained && !ingestTouched) setIngestLimit(abstractOnly ? maxIngest : Math.min(40, maxIngest));
  }, [retained, maxIngest, abstractOnly, ingestTouched]);
  useEffect(() => {
    api.papers(sessionId, { limit: 1 }).then((r) => setWithFiche(r.with_fiche)).catch(() => undefined);
  }, [sessionId, job?.status]);

  // Reprend un traitement en cours pour cette session (après rechargement de la page).
  useEffect(() => {
    api.session(sessionId).then((r) => {
      const last = r.jobs.filter((j) => j.kind === "pipeline").at(-1);
      if (last) setJob(last);
    }).catch(() => undefined);
  }, [sessionId]);

  const newFiches = steps.includes("fiches") && retained !== undefined && withFiche !== null
    ? Math.max(0, Math.min(fichesLimit, retained - withFiche)) : 0;
  const synthesisOf = 0;
  const cost = estimateRequests(newFiches, synthesisOf);
  const synthesisDone = job?.status === "completed" && (job.progress ?? []).some((p) => p.includes("synthèse : terminé"));
  const usesLlm = cost.writer + cost.critic > 0;
  const clamp = (v: number, max: number) => Math.min(Math.max(Math.round(v) || 1, 1), max);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setSending(true);
    try {
      await launch(steps, clamp(ingestLimit, maxIngest), clamp(fichesLimit, MAX_FICHES));
    } catch (err) {
      setError(err instanceof ApiError ? err : new ApiError(0, String(err)));
    } finally {
      setSending(false);
    }
  }

  return (
    <section className="space-y-5">
      <div>
        <h2 className="mt-0">Traitements</h2>
        <p className="muted text-sm">
          Les étapes s'enchaînent dans l'ordre et peuvent durer longtemps (quotas gratuits du LLM). L'annulation
          prend effet à la fin de l'étape en cours. Les sessions déjà auditées sont figées ; les résultats produits
          ici ne sont pas audités.
        </p>
      </div>
      <form className="form md:grid-cols-2" onSubmit={submit}>
        <p className="md:col-span-2 m-0 text-sm text-slate-600 dark:text-[#9cb6ad]">
          La <b>synthèse</b> se génère à partir des articles que vous choisissez : cochez-les dans l'onglet{" "}
          <Link to={`/sessions/${sessionId}/papers`}>« Fiches »</Link>, puis « Générer la synthèse ».
        </p>
        <fieldset className="md:col-span-2 grid gap-3 sm:grid-cols-2">
          <legend>Étapes</legend>
          {STEPS.map(([key, label, help], idx) => {
            const active = steps.includes(key);
            return (
              <label
                key={key}
                className={`check cursor-pointer items-start rounded-xl border p-3.5 transition ${
                  active
                    ? "border-brand-300 bg-brand-50/90 shadow-xs dark:border-brand-400/40 dark:bg-brand-500/12"
                    : "border-slate-200/90 bg-white/70 hover:border-slate-300 dark:border-[#243730] dark:bg-[#121c19] dark:hover:border-[#355248]"
                }`}
              >
                <input
                  type="checkbox"
                  className="mt-1"
                  checked={active}
                  onChange={(e) => setSteps(e.target.checked ? [...steps, key] : steps.filter((s) => s !== key))}
                />
                <span className="min-w-0 flex-1">
                  <span className="flex items-center gap-2">
                    <span className={`inline-flex h-5 w-5 items-center justify-center rounded-md text-[0.68rem] font-semibold ${
                      active
                        ? "bg-brand-700 text-white dark:bg-brand-400 dark:text-[#0b1210]"
                        : "bg-slate-200/80 text-slate-600 dark:bg-[#1f302a] dark:text-[#8ea59d]"
                    }`}>
                      {idx + 1}
                    </span>
                    <b className="font-semibold text-ink dark:text-ink-dark">{label}</b>
                  </span>
                  <span className="muted mt-1 block text-xs leading-relaxed">
                    {key === "ingest" && abstractOnly ? "résumés des articles, découpage, index de recherche"
                      : key === "fiches" && abstractOnly
                        ? "une fiche par article, chaque affirmation vérifiée contre le résumé (LLM gratuit Groq)" : help}
                  </span>
                </span>
              </label>
            );
          })}
        </fieldset>
        <label>Articles à ingérer ({citationRanked ? "les plus cités d'abord" : "par ordre de pertinence"})
          <input type="number" min={1} max={maxIngest} value={ingestLimit}
            onChange={(e) => { setIngestTouched(true); setIngestLimit(Number(e.target.value)); }}
            onBlur={() => setIngestLimit(clamp(ingestLimit, maxIngest))} />
          <span className="muted text-xs font-normal">
            Maximum {maxIngest} : {retained ? `les ${retained} articles de la session` : "plafond de l'API"}.
          {abstractOnly && " Par défaut, toute la session : sans PDF, c'est rapide et sans quota Groq."}{" "}
            Ceux déjà ingérés ne sont pas refaits.
          </span>
        </label>
        <label>Fiches à générer{citationRanked ? " (les plus cités d'abord)" : ""}
          <input type="number" min={1} max={MAX_FICHES} value={fichesLimit}
            onChange={(e) => setFichesLimit(Number(e.target.value))} onBlur={() => setFichesLimit(clamp(fichesLimit, MAX_FICHES))} />
          <span className="muted text-xs font-normal">
            Maximum {MAX_FICHES} par traitement (quotas gratuits) ; relancez pour en ajouter. Les fiches déjà faites
            sont gardées.
          </span>
        </label>
        {usesLlm && (
          <p className={`md:col-span-2 m-0 rounded-xl px-4 py-3 text-sm ${
            Math.max(cost.writer, cost.critic) > QUOTA_PER_DAY
              ? "bg-amber-50 text-amber-900 dark:bg-amber-500/10 dark:text-amber-200"
              : "bg-slate-50 text-slate-600 dark:bg-[#0e1714] dark:text-[#9cb6ad]"}`}>
            Estimation : environ <b>{cost.writer}</b> requêtes Groq au rédacteur et <b>{cost.critic}</b> au relecteur
            ({newFiches} fiche{newFiches > 1 ? "s" : ""} à générer
            {synthesisOf >= 2 ? `, synthèse de ${synthesisOf} articles` : ""}). Le quota gratuit est de
            {" "}{QUOTA_PER_DAY} requêtes par jour et par modèle, rendues 24 h après usage.
            {Math.max(cost.writer, cost.critic) > QUOTA_PER_DAY
              && " Cela dépasse le quota d'une journée : réduisez les fiches ou lancez la synthèse un autre jour."}
          </p>
        )}
        <div className="md:col-span-2 actions">
          {!steps.length && (
            <span className="warn-text mr-auto inline-flex items-center gap-1.5 text-sm">
              <AlertTriangleIcon size={15} /> Choisissez au moins une étape.
            </span>
          )}
          <button type="submit" className="btn-accent" disabled={!steps.length || sending || running}>
            <SlidersIcon size={15} />
            {running ? "En cours…" : "Lancer"}
          </button>
        </div>
      </form>
      {error && <ErrorBox error={error} />}
      <PipelineProgress sessionId={sessionId} tracker={tracker} />
      {synthesisDone && (
        <Link to={`/sessions/${sessionId}/synthesis`} className="inline-flex items-center gap-1.5 font-medium">
          Voir la synthèse <ArrowRightIcon size={15} />
        </Link>
      )}
    </section>
  );
}
