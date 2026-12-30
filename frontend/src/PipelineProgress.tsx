import { useEffect, useRef, useState, type ReactNode } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { api, type Job, type PipelineStep, type StepProgress } from "./api";
import { Badge } from "./components";
import { useAdmin } from "./role";

const DONE = ["completed", "partial", "failed", "cancelled", "interrupted"];
const labels: Record<string, string> = {
  queued: "En attente", running: "En cours", completed: "Terminé", partial: "Résultats partiels",
  failed: "Échec", cancelled: "Annulé", interrupted: "Interrompu",
};

type Follow = { job: Job; steps: PipelineStep[] };

function destination(steps: PipelineStep[]) {
  if (steps.includes("synthesis")) return "synthesis";
  if (steps.includes("fiches")) return "papers";
  return steps.includes("trends") ? "forecasts" : "papers";
}

// L’état de navigation associe le suivi à cette page, y compris après rechargement.
export function useLaunchPipeline(sessionId: string) {
  const navigate = useNavigate();
  const active = useRef(false);
  useEffect(() => {
    active.current = true;
    return () => { active.current = false; };
  }, []);
  return async (steps: PipelineStep[], ingestLimit: number, fichesLimit: number, ids?: string[]) => {
    const job = await api.pipeline(sessionId, steps, ingestLimit, fichesLimit, ids);
    if (!active.current) return;
    navigate(`/sessions/${sessionId}/${destination(steps)}`, { state: { follow: { job, steps } } });
    window.scrollTo(0, 0);
  };
}

export function usePipelineJob(initial: Job | null) {
  const [job, setJob] = useState(initial);
  const [message, setMessage] = useState("");
  const running = job !== null && !DONE.includes(job.status);
  useEffect(() => {
    if (!running || !job) return;
    let active = true;
    let timer: number;
    const read = async () => {
      try {
        const next = await api.job(job.id);
        if (!active) return;
        setMessage("");
        setJob(next);
        if (DONE.includes(next.status)) return;
      } catch {
        if (active) setMessage("Suivi momentanément indisponible. Nouvelle tentative en cours…");
      }
      if (active) timer = window.setTimeout(read, 1500);
    };
    read();
    return () => { active = false; window.clearTimeout(timer); };
  }, [job?.id, running]);
  const cancel = async () => {
    if (!job) return;
    try {
      const next = await api.cancelJob(job.id);
      setJob(current => current && !DONE.includes(current.status) ? next : current);
    } catch { setMessage("Impossible d’annuler. Réessayez."); }
  };
  return { job, setJob, running, cancel, message };
}

function LiveStep({ p }: { p: StepProgress }) {
  const fiches = p.step === "fiches";
  const pct = p.total ? Math.round((100 * p.done) / p.total) : 0;
  const text = fiches
    ? `Fiche ${p.done} / ${p.total}${p.failures ? ` (${p.failures} en échec)` : ""}`
    : p.total ? `Passe ${Math.min(p.done + 1, p.total)} / ${p.total} : ${p.label}${p.detail ? ` (${p.detail})` : ""}`
      : `Préparation : ${p.label}`;
  return (
    <div className="mt-3 space-y-1.5" aria-live="polite">
      <div className="flex justify-between gap-3 text-sm"><span>{text}</span><span className="tabular-nums">{pct} %</span></div>
      <div className="h-2 overflow-hidden rounded-full bg-slate-100 dark:bg-[#1c2c27]" role="progressbar"
        aria-valuemin={0} aria-valuemax={100} aria-valuenow={pct} aria-label={fiches ? "Fiches" : "Synthèse"}>
        <div className="h-full rounded-full bg-brand-600 transition-all duration-500" style={{ width: `${pct}%` }} />
      </div>
    </div>
  );
}

export function PipelineProgress({ sessionId, tracker, title = "Traitement" }: {
  sessionId: string; tracker: ReturnType<typeof usePipelineJob>; title?: string;
}) {
  const { job, running, cancel, message } = tracker;
  const [live, setLive] = useState<StepProgress | null>(null);
  // Avancement de l'étape longue en cours (fiches ou synthèse), écrit par les services.
  const current = job && !DONE.includes(job.status) ? (job.progress ?? []).at(-1) ?? "" : "";
  const liveStep = current.includes("fiches scientifiques : en cours") ? "fiches"
    : current.includes("synthèse : en cours") ? "synthesis" : null;
  useEffect(() => {
    if (!job || !liveStep) { setLive(null); return; }
    let active = true;
    const since = Date.parse(job.created_at);
    const read = () => api.pipelineProgress(sessionId).then((r) => {
      if (!active) return;
      const p = r[liveStep];
      setLive(p && Date.parse(p.updated_at) >= since ? p : null);  // ignore un fichier d'un traitement précédent
    }).catch(() => undefined);
    read();
    const t = setInterval(read, 2000);
    return () => { active = false; clearInterval(t); };
  }, [job?.id, job?.created_at, liveStep, sessionId]);

  if (!job) return null;
  return (
    <div className="card">
      <p className="flex flex-wrap items-center gap-2.5 text-sm" aria-live="polite">
        {running && (
          <span className="h-4 w-4 animate-spin rounded-full border-2 border-slate-300 border-t-brand-600 dark:border-[#2a3f37] dark:border-t-brand-400" />
        )}
        <strong>{title}</strong>
        <Badge tone={job.status === "completed" ? "good" : running ? "warn" : "bad"}>{labels[job.status] ?? job.status}</Badge>
        {running && !job.cancel_requested && (
          <button className="link ml-auto text-sm" onClick={cancel}>Annuler</button>
        )}
        {job.cancel_requested && running && <span className="muted text-sm">annulation demandée</span>}
      </p>
      {(job.progress ?? []).length > 0 && (
        <ol className="mt-3 list-decimal space-y-1.5 rounded-xl bg-slate-50/80 py-3 pl-9 pr-4 text-sm text-ink/90 dark:bg-[#0e1714] dark:text-ink-dark/85">
          {(job.progress ?? []).map((p, i) => <li key={i}>{p}</li>)}
        </ol>
      )}
      {live && <LiveStep p={live} />}
      {message && <p role="status" className="muted mt-2 text-sm">{message}</p>}
      {job.errors.map(e => <p key={e} role="alert" className="warn-text mt-2 text-sm">{e}</p>)}
    </div>
  );
}

export function PipelineResults({ sessionId, children }: { sessionId: string; children: ReactNode }) {
  const { state } = useLocation();
  const follow: Follow | undefined = state?.follow;
  if (!useAdmin() || !follow || follow.job.session_id !== sessionId) return children;
  return <Following key={follow.job.id} follow={follow} sessionId={sessionId}>{children}</Following>;
}

function Following({ follow, sessionId, children }: { follow: Follow; sessionId: string; children: ReactNode }) {
  const navigate = useNavigate();
  const tracker = usePipelineJob(follow.job);
  const { job, running } = tracker;
  const first = destination(follow.steps);
  const combined = first === "papers" && follow.steps.includes("trends");
  const papersReady = combined && job?.progress?.some(p => p.includes("fiches scientifiques : terminé"));
  const base = `/sessions/${sessionId}`;
  useEffect(() => {
    if (job?.status !== "completed") return;
    navigate(`${base}/${combined ? "forecasts" : first}`, { replace: true });
    window.scrollTo(0, 0);
  }, [base, first, combined, job?.status, navigate]);

  const title = first === "synthesis" ? "Synthèse des articles" :
    first === "forecasts" || papersReady ? "Tendances et prévisions" :
    follow.steps.includes("fiches") ? "Fiches de lecture" : "Préparation des articles";
  return <div className="space-y-4">
    <PipelineProgress sessionId={sessionId} tracker={tracker} title={title} />
    {running && combined && <p className="muted text-sm">
      {papersReady ? "Les fiches sont disponibles ci-dessous." : "Les fiches s’afficheront ici dès qu’elles seront prêtes."}
      {" "}La page des tendances s’ouvrira à la fin du calcul.
    </p>}
    {!running && job?.status !== "completed" && <div className="flex gap-5 text-sm">
      <Link to={base + "/pipeline"}>Retour aux traitements</Link>
      <Link to={base + "/papers"}>Voir les articles disponibles</Link>
    </div>}
    {papersReady && children}
  </div>;
}
