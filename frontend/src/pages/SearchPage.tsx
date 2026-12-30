import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api, ApiError, type CollectionProgress, type Job, type SearchFilters } from "../api";
import { Badge, ErrorBox } from "../components";
import QueryInput from "../QueryInput";
import { AlertTriangleIcon, ArrowRightIcon, CheckCircleIcon, SearchIcon } from "../icons";

const TYPES = ["article", "preprint", "review"];
const DONE = ["completed", "partial", "failed", "cancelled", "interrupted"];
const MAX_ARTICLES = 500; // plafond de l'API
const RULES = [
  "Articles avec abstract uniquement",
  "Articles ayant au minimum une citation",
  "Classement automatique par citations décroissantes",
  "Suppression automatique des doublons",
];

const splitKeywords = (text: string) => [...new Set(
  text.split(/[,;]/).map((k) => k.replace(/["()|]/g, " ").replace(/\s+/g, " ").trim()).filter(Boolean),
)];

function Progress({ p }: { p: CollectionProgress }) {
  const counters: [string, number][] = [
    ["Articles examinés", p.examined], ["Sans abstract", p.no_abstract], ["Sans citations", p.no_citation],
    ["Hors sujet", p.off_topic], ["Doublons", p.duplicates], ["Restant à récupérer", p.remaining],
  ];
  return (
    <div className="collect-progress space-y-2.5 pt-1">
      <div className="flex flex-wrap items-baseline justify-between gap-2 text-sm">
        <b>Articles valides : {p.valid} / {p.target}</b>
        <span className="font-semibold tabular-nums">Progression : {p.percent} %</span>
      </div>
      <div className="h-2 overflow-hidden rounded-full bg-slate-100 dark:bg-[#1c2c27]" role="progressbar"
        aria-label="Articles valides collectés" aria-valuemin={0} aria-valuemax={100} aria-valuenow={p.percent}>
        <div className="h-full rounded-full bg-brand-600 transition-all duration-500" style={{ width: `${p.percent}%` }} />
      </div>
      <dl className="grid grid-cols-2 gap-x-6 gap-y-1 text-sm sm:grid-cols-3">
        {counters.map(([label, value]) => (
          <div key={label} className="flex justify-between gap-2">
            <dt className="muted">{label}</dt>
            <dd className="font-medium tabular-nums">{value.toLocaleString("fr-FR")}</dd>
          </div>
        ))}
      </dl>
      <p className="muted text-xs">
        {p.matching !== null && `${p.matching.toLocaleString("fr-FR")} travaux correspondent aux critères chez OpenAlex. `}
        OpenAlex écarte lui-même les articles sans résumé ou sans citation : ces compteurs ne montrent que ceux qui ont
        passé son filtre.
      </p>
    </div>
  );
}

export default function SearchPage() {
  const navigate = useNavigate();
  const [f, setF] = useState<SearchFilters>({
    query: '"explainable artificial intelligence" OR "explainable AI"', keywords: [], year_start: 2017,
    year_end: 2025, types: [...TYPES], languages: ["en"], min_citations: null, max_results: 100,
  });
  const [keywords, setKeywords] = useState("");
  const [error, setError] = useState<ApiError | null>(null);
  const [job, setJob] = useState<Job | null>(null);
  const [progress, setProgress] = useState<CollectionProgress | null>(null);
  const [sending, setSending] = useState(false);

  useEffect(() => {
    if (!job || DONE.includes(job.status)) return;
    const t = setInterval(() => api.job(job.id).then(setJob).catch(() => undefined), 1500);
    return () => clearInterval(t);
  }, [job]);

  useEffect(() => {
    if (job?.status !== "completed" || !job.session_id) return;
    navigate(`/sessions/${job.session_id}/papers`);
    window.scrollTo(0, 0);
  }, [job?.status, job?.session_id, navigate]);

  useEffect(() => {
    if (!job?.session_id) return;
    api.progress(job.session_id).then((p) => { if ("target" in p) setProgress(p); }).catch(() => undefined);
  }, [job]);

  const set = <K extends keyof SearchFilters>(k: K, v: SearchFilters[K]) => setF({ ...f, [k]: v });
  const list = splitKeywords(keywords);
  const invalid =
    f.query.trim().length < 2 ? "Saisissez un sujet de recherche."
      : /[,|]/.test(f.query) ? "Le sujet ne doit contenir ni virgule ni « | » (utilisez les mots-clés)."
        : list.length > 8 ? "8 mots-clés au maximum."
          : list.some((k) => k.length > 80) ? "Un mot-clé est limité à 80 caractères."
            : f.year_start > f.year_end ? "L'année de début doit précéder l'année de fin."
              : f.max_results < 1 || f.max_results > MAX_ARTICLES ? `Entre 1 et ${MAX_ARTICLES} articles.`
                : !f.types.length ? "Choisissez au moins un type de publication." : "";

  const running = job !== null && !DONE.includes(job.status);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setProgress(null);
    setSending(true);
    try {
      setJob(await api.createSession({ ...f, keywords: list }));
    } catch (err) {
      setError(err instanceof ApiError ? err : new ApiError(0, String(err)));
    } finally {
      setSending(false);
    }
  }

  return (
    <section className="page-enter mt-6 space-y-5">
      <div>
        <p className="inline-flex items-center gap-1.5 text-[0.7rem] font-semibold uppercase tracking-wider text-brand-700 dark:text-brand-300">
          <SearchIcon size={13} /> Collecte OpenAlex
        </p>
        <h1 className="mt-1">Nouvelle recherche</h1>
        <p className="muted mt-1 max-w-3xl text-sm">
          Les articles s’afficheront automatiquement à la fin de la recherche. Vous pourrez ensuite
          sélectionner les articles à synthétiser ou lancer la génération des fiches et des tendances.
        </p>
      </div>
      <form className="form relative" onSubmit={submit}>
        <div className="brand-accent-bar absolute inset-x-0 top-0 h-1 rounded-t-2xl" aria-hidden="true" />
        {/* Pas de <label> englobant : un clic dans la liste des suggestions serait renvoyé au champ. */}
        <div className="wide flex flex-col gap-1.5 pt-1 text-sm font-medium text-slate-700 dark:text-slate-300">
          <label htmlFor="query">Sujet de recherche</label>
          <QueryInput value={f.query} onChange={(v) => set("query", v)} />
          <span className="text-xs font-normal text-slate-500">
            En anglais. Guillemets pour une expression exacte, OR pour des variantes. Tapez 3 lettres pour voir des
            suggestions.
          </span>
        </div>
        <label className="wide">Mots-clés (facultatif)
          <input value={keywords} maxLength={400} placeholder="Ex. : toxicity, solubility"
            onChange={(e) => setKeywords(e.target.value)} />
          <span className="text-xs font-normal text-slate-500">
            Séparés par des virgules. Chaque article doit en mentionner au moins un.
          </span>
        </label>
        <label>Année de début
          <input type="number" value={f.year_start} min={1900} max={2100}
            onChange={(e) => set("year_start", Number(e.target.value))} />
        </label>
        <label>Année de fin
          <input type="number" value={f.year_end} min={1900} max={2100}
            onChange={(e) => set("year_end", Number(e.target.value))} />
        </label>
        <label>Nombre d'articles à extraire
          <input type="number" value={f.max_results} min={1} max={MAX_ARTICLES}
            onChange={(e) => set("max_results", Number(e.target.value))} />
        </label>
        <label>Citations minimum (facultatif)
          <input type="number" min={1} value={f.min_citations ?? ""} placeholder="1"
            onChange={(e) => set("min_citations", e.target.value === "" ? null : Number(e.target.value))} />
        </label>
        <fieldset className="gap-2 px-3 py-2.5 md:col-span-2">
          <legend>Types</legend>
          {TYPES.map((t) => {
            const checked = f.types.includes(t);
            return (
              <label
                key={t}
                className={`check cursor-pointer rounded-lg border px-2.5 py-1.5 text-xs font-medium transition sm:text-sm ${
                  checked
                    ? "border-brand-300 bg-brand-50 text-brand-800 dark:border-brand-400/40 dark:bg-brand-500/15 dark:text-brand-200"
                    : "border-slate-200 bg-white/80 hover:border-slate-300 dark:border-[#283e36] dark:bg-[#121c19] dark:hover:border-[#355248]"
                }`}
              >
                <input
                  type="checkbox"
                  checked={checked}
                  onChange={(e) => set("types", e.target.checked ? [...f.types, t] : f.types.filter((x) => x !== t))}
                />
                {t}
              </label>
            );
          })}
        </fieldset>
        <ul className="search-rules wide m-0 grid list-none gap-1.5 space-y-0 rounded-xl bg-brand-50 px-4 py-3 text-sm text-brand-800 sm:grid-cols-2 dark:bg-brand-500/10 dark:text-brand-200">
          {RULES.map((r) => (
            <li key={r} className="flex items-center gap-2"><CheckCircleIcon size={14} /> {r}</li>
          ))}
        </ul>
        <div className="wide actions">
          {invalid && (
            <span className="warn-text mr-auto inline-flex items-center gap-1.5 text-sm">
              <AlertTriangleIcon size={15} /> {invalid}
            </span>
          )}
          <button type="submit" className="btn-accent" disabled={Boolean(invalid) || sending || running}>
            <SearchIcon size={15} />
            {running ? "Recherche en cours…" : "Lancer la recherche"}
          </button>
        </div>
      </form>
      {error && <ErrorBox error={error} />}
      {job && (
        <div className="card space-y-2" aria-live="polite">
          <p className="flex flex-wrap items-center gap-2.5 text-sm">
            {running && (
              <span className="h-4 w-4 animate-spin rounded-full border-2 border-slate-300 border-t-brand-600 dark:border-[#2a3f37] dark:border-t-brand-400" />
            )}
            <span>Traitement <code className="ref">{job.id.slice(0, 8)}</code></span>
            <Badge tone={job.status === "completed" ? "good" : running ? "warn" : "bad"}>{job.status}</Badge>
            {running && (
              <button type="button" className="link ml-auto text-sm" onClick={() => api.cancelJob(job.id).then(setJob)}>
                Annuler
              </button>
            )}
          </p>
          {progress && <Progress p={progress} />}
          {job.errors.map((e) => <p key={e} className="warn-text text-sm">{e}</p>)}
          {DONE.includes(job.status) && job.session_id && job.status !== "failed" && (
            <p className="pt-1">
              <Link to={`/sessions/${job.session_id}/papers`} className="inline-flex items-center gap-1.5 font-medium">
                Voir les articles de la session <ArrowRightIcon size={15} />
              </Link>
            </p>
          )}
        </div>
      )}
    </section>
  );
}
