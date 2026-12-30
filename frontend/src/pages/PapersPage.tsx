import { useEffect, useState } from "react";
import { useLaunchPipeline } from "../PipelineProgress";
import { Link } from "react-router-dom";
import { api, ApiError, type PapersQuery } from "../api";
import { ABSTRACT_SESSION_LABELS, ACCESS_LABELS, AccessBadge, Badge, ErrorBox, Loading } from "../components";
import { AlertTriangleIcon, ArrowLeftIcon, ArrowRightIcon, SearchIcon, SparklesIcon, XIcon } from "../icons";
import { MAX_SELECTION, QUOTA_PER_DAY, estimateRequests } from "../quota";
import { useApi } from "../useApi";

const PAGE = 25;

type Picked = Record<string, { title: string; has_fiche: boolean }>;
const storageKey = (sessionId: string) => `sf-selection-${sessionId}`;

// Sélection gardée dans l'onglet : elle survit au changement de page, de filtre, ou à l'ouverture d'un article.
function useSelection(sessionId: string) {
  const [picked, setPicked] = useState<Picked>(() => {
    try { return JSON.parse(sessionStorage.getItem(storageKey(sessionId)) ?? "{}"); } catch { return {}; }
  });
  useEffect(() => { sessionStorage.setItem(storageKey(sessionId), JSON.stringify(picked)); }, [sessionId, picked]);
  return [picked, setPicked] as const;
}

function SelectionBar({ sessionId, picked, clear }: { sessionId: string; picked: Picked; clear: () => void }) {
  const launch = useLaunchPipeline(sessionId);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const ids = Object.keys(picked);
  const newFiches = ids.filter((id) => !picked[id].has_fiche).length;
  const cost = estimateRequests(newFiches, ids.length);
  async function generate() {
    setError(null);
    setSending(true);
    try {
      await launch(["ingest", "fiches", "synthesis"], 40, Math.min(MAX_SELECTION, ids.length), ids);
      sessionStorage.removeItem(storageKey(sessionId));
      clear();
    } catch (err) {
      setError(err instanceof ApiError ? err : new ApiError(0, String(err)));
    } finally {
      setSending(false);
    }
  }
  return (
    <div className="selection-bar card sticky bottom-4 z-10 space-y-2 border-brand-300 p-4 shadow-lg dark:border-brand-400/40">
      <div className="flex flex-wrap items-center gap-3">
        <span className="text-sm">
          <b className="tabular-nums">{ids.length}</b> article{ids.length > 1 ? "s" : ""} sélectionné{ids.length > 1 ? "s" : ""}
          <span className="muted"> (de 2 à {MAX_SELECTION})</span>
        </span>
        <button type="button" className="link text-sm" onClick={clear}>Tout désélectionner</button>
        <button type="button" className="btn-accent ml-auto" disabled={ids.length < 2 || sending} onClick={generate}>
          <SparklesIcon size={15} /> {sending ? "Lancement…" : "Générer la synthèse"}
        </button>
      </div>
      <p className="muted m-0 text-xs">
        {newFiches > 0 ? `${newFiches} fiche${newFiches > 1 ? "s" : ""} à générer d'abord, puis la synthèse` : "Synthèse"}{" "}
        de ces {ids.length} articles : environ {cost.writer} requêtes Groq au rédacteur et {cost.critic} au relecteur
        (quota de {QUOTA_PER_DAY} par jour et par modèle). La synthèse affichée sera remplacée ; la précédente est conservée.
        {Math.max(cost.writer, cost.critic) > QUOTA_PER_DAY && " Cela dépasse le quota d'une journée : choisissez moins d'articles."}
      </p>
      <SelectionWarning sessionId={sessionId} ids={ids} />
      {error && <ErrorBox error={error} />}
    </div>
  );
}

// Un thème de synthèse exige au moins deux articles sur la même question : on prévient avant de lancer si les
// articles choisis ne partagent aucun mot-clé OpenAlex (indication, pas une certitude).
function SelectionWarning({ sessionId, ids }: { sessionId: string; ids: string[] }) {
  const key = [...ids].sort().join(",");
  const { data } = useApi(() => (ids.length >= 2 ? api.selectionCheck(sessionId, ids) : Promise.resolve(null)),
    [sessionId, key]);
  if (ids.length < 2 || !data || data.total !== ids.length) return null;
  const n = data.checked;
  const shared = data.shared.slice(0, 4).map((k) => `${k.keyword} (${k.count}/${n})`).join(", ");
  const s = (k: number, word = "s") => (k > 1 ? word : "");
  const unchecked = data.unchecked.length > 0 && data.verdict !== "unknown" && (
    <p className="muted m-0 text-xs">
      Non vérifié{s(data.unchecked.length)} (aucun mot-clé OpenAlex) : {data.unchecked.length} article{s(data.unchecked.length)}.
    </p>
  );
  // Fiches sans résultat : revues dont le résumé dit seulement ce qu'elles couvrent.
  const descriptive = data.descriptive ?? [];
  const reviews = descriptive.length >= 2 && descriptive.length * 2 >= (data.with_fiche ?? 0) && (
    <p className="muted m-0 text-xs">
      {descriptive.length} fiche{s(descriptive.length)} sur {data.with_fiche} ne contien{s(descriptive.length, "nent") || "t"} que
      des descriptions (ce que l'article couvre, souvent une revue), sans résultat : la synthèse comparera surtout leur
      contenu, avec peu de points partagés.
    </p>
  );
  if (data.verdict === "unknown") {
    return <p className="muted m-0 text-xs">Thème commun non vérifiable : mots-clés OpenAlex inconnus pour ces articles.</p>;
  }
  if (data.verdict === "related") {
    return <>
      <p className="m-0 text-xs text-brand-700 dark:text-brand-300">Mots-clés communs : {shared}.</p>
      {reviews}
      {unchecked}
    </>;
  }
  const broad = data.shared.filter((k) => k.broad);
  return (
    <>
      <div className="box warn flex items-start gap-2.5 text-sm" role="alert">
        <AlertTriangleIcon size={17} className="mt-0.5 shrink-0 text-amber-600 dark:text-amber-400" />
        {data.verdict === "unrelated" ? (
          <span>
            <b>Ces {n} articles ne partagent aucun mot-clé.</b> Ils traitent probablement de questions différentes : la
            synthèse risque de ne trouver aucun thème commun et de rester vide, tout en consommant des requêtes Groq.
            Choisissez des articles qui ont un mot-clé commun (filtre « Mot-clé commun »).
          </span>
        ) : data.verdict === "broad" ? (
          <span>
            <b>Lien trop général :</b> le seul mot-clé commun ({broad.map((k) => `${k.keyword}, présent dans ${k.session_count} des
            ${data.session_total} articles de la session`).join(" ; ")}) recouvre des sujets très variés. Ces articles
            peuvent traiter de questions différentes, et la synthèse risque de ne trouver aucun thème commun. Ajoutez un
            mot-clé plus précis, partagé par moins d'articles.
          </span>
        ) : (
          <div className="space-y-1">
            <span>
              <b>{data.isolated.length} article{s(data.isolated.length)} sur {n} ne partage{s(data.isolated.length, "nt")} aucun
              mot-clé avec les autres</b> et risque{s(data.isolated.length, "nt")} de rester hors des thèmes de la synthèse :
            </span>
            <ul className="m-0 list-disc pl-5">
              {data.isolated.map((p) => <li key={p.openalex_id}>{p.title}</li>)}
            </ul>
            <span className="muted text-xs">Mots-clés communs aux autres : {shared}.</span>
          </div>
        )}
      </div>
      <p className="muted m-0 text-xs">
        D'après les mots-clés attribués par OpenAlex : c'est une indication, pas une certitude. Vous pouvez quand même
        lancer la synthèse.
      </p>
      {reviews}
      {unchecked}
    </>
  );
}
const SORTS: { key: NonNullable<PapersQuery["sort"]>; label: string; hint: string }[] = [
  { key: "rank", label: "Pertinence", hint: "ordre de pertinence d'OpenAlex pour la requête" },
  { key: "year", label: "Année", hint: "année de publication" },
  { key: "citations", label: "Citations", hint: "nombre de citations dans OpenAlex" },
];

export default function PapersPage({ sessionId, abstractOnly = false, citationRanked = false }:
  { sessionId: string; abstractOnly?: boolean; citationRanked?: boolean }) {
  // Session « résumé seulement » : ni métadonnées seules ni échec de téléchargement possibles.
  const accessOptions = abstractOnly ? ABSTRACT_SESSION_LABELS : ACCESS_LABELS;
  const [sort, setSort] = useState<NonNullable<PapersQuery["sort"]>>("rank");
  const [order, setOrder] = useState<"asc" | "desc" | undefined>(undefined);
  const [access, setAccess] = useState("");
  const [fiche, setFiche] = useState<"" | "yes" | "no">("");
  const [yearMin, setYearMin] = useState("");
  const [yearMax, setYearMax] = useState("");
  const [keyword, setKeyword] = useState("");
  const [q, setQ] = useState("");
  const [query, setQuery] = useState("");  // recherche appliquée après une courte pause de frappe
  const [offset, setOffset] = useState(0);

  useEffect(() => { const t = setTimeout(() => setQuery(q), 300); return () => clearTimeout(t); }, [q]);
  useEffect(() => setOffset(0), [sort, order, access, fiche, yearMin, yearMax, keyword, query]);

  // Session triée par citations : la « pertinence » n'existe pas, et l'accès ne change rien (résumés).
  const sorts = citationRanked ? SORTS.filter((s) => s.key !== "rank") : SORTS;
  const sortKey = citationRanked && sort === "rank" ? "citations" : sort;

  const params: PapersQuery = {
    sort: sortKey, order, access: access || undefined, limit: PAGE, offset, q: query || undefined,
    year_min: yearMin ? Number(yearMin) : undefined, year_max: yearMax ? Number(yearMax) : undefined,
    has_fiche: fiche === "" ? undefined : fiche === "yes", keyword: keyword || undefined,
  };
  const { data, error, loading } = useApi(() => api.papers(sessionId, params), [sessionId, JSON.stringify(params)]);
  const [picked, setPicked] = useSelection(sessionId);
  const count = Object.keys(picked).length;
  const toggle = (p: { openalex_id: string; title: string; has_fiche?: boolean }) => setPicked((cur) => {
    const next = { ...cur };
    if (next[p.openalex_id]) delete next[p.openalex_id];
    else if (Object.keys(next).length < MAX_SELECTION) next[p.openalex_id] = { title: p.title, has_fiche: Boolean(p.has_fiche) };
    return next;
  });
  const pageIds = data?.items.map((p) => p.openalex_id) ?? [];
  const selectedOnPage = pageIds.filter((id) => picked[id]).length;
  const allOnPage = selectedOnPage > 0 && selectedOnPage === pageIds.length;
  const clearPage = selectedOnPage > 0 && (allOnPage || count >= MAX_SELECTION);
  const togglePage = () => setPicked((cur) => {
    const next = { ...cur };
    if (clearPage) pageIds.forEach((id) => delete next[id]);
    else for (const p of data?.items ?? []) {
      if (Object.keys(next).length >= MAX_SELECTION) break;
      next[p.openalex_id] = { title: p.title, has_fiche: Boolean(p.has_fiche) };
    }
    return next;
  });
  // Ordre affiché : celui demandé, sinon l'ordre par défaut du tri (plus pertinent, plus récent, plus cité).
  const effective = order ?? (sortKey === "rank" ? "asc" : "desc");
  const filtered = access || fiche || yearMin || yearMax || keyword || query;
  // Mots-clés communs aux articles des autres filtres ; celui choisi reste proposé même s'il n'y est plus.
  const shared = data?.shared_keywords ?? [];
  const keywordOptions = keyword && !shared.some((k) => k.keyword === keyword)
    ? [{ keyword, count: data?.total ?? 0 }, ...shared] : shared;
  const keywordHint = data && !data.keywords_available
    ? "Session collectée avant l'ajout des mots-clés : commande « paper-keywords » pour les compléter"
    : "Mots-clés attribués par OpenAlex, communs à au moins deux articles : choisissez-en un pour retrouver les articles "
      + "qui traitent de la même question, puis sélectionnez-les pour la synthèse";

  return (
    <section className="space-y-4">
      <div className="card space-y-4 p-4 sm:p-5">
        <div className="flex flex-wrap items-center gap-3">
          <div
            className="inline-flex rounded-xl border border-slate-200/80 bg-slate-100/90 p-1 dark:border-[#243730] dark:bg-[#0e1714]"
            role="group"
            aria-label="Trier par"
          >
            {sorts.map((s) => (
              <button
                key={s.key}
                type="button"
                title={s.hint}
                className={`rounded-lg px-3 py-1.5 text-xs font-medium shadow-none sm:text-sm ${
                  sortKey === s.key
                    ? "bg-white text-ink shadow-xs hover:bg-white dark:bg-[#1b2d27] dark:text-brand-200 dark:hover:bg-[#1b2d27]"
                    : "bg-transparent text-slate-600 hover:bg-white/60 hover:text-ink dark:bg-transparent dark:text-[#8ea59d] dark:hover:bg-[#15221d] dark:hover:text-ink-dark"
                }`}
                onClick={() => { setSort(s.key); setOrder(undefined); }}
              >
                {s.label}
              </button>
            ))}
          </div>
          <button
            type="button"
            className="ghost px-3 text-xs sm:text-sm"
            title="Inverser l'ordre"
            onClick={() => setOrder(effective === "asc" ? "desc" : "asc")}
          >
            {sortKey === "rank"
              ? (effective === "asc" ? "↑ Plus pertinent d'abord" : "↓ Moins pertinent d'abord")
              : sortKey === "year"
                ? (effective === "desc" ? "↓ Plus récent d'abord" : "↑ Plus ancien d'abord")
                : (effective === "desc" ? "↓ Plus cité d'abord" : "↑ Moins cité d'abord")}
          </button>
          <div className="relative min-w-56 flex-1">
            <SearchIcon size={15} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-slate-400 dark:text-[#6f8980]" />
            <input
              className="w-full pl-9 pr-8"
              placeholder="Rechercher dans les titres…"
              value={q}
              onChange={(e) => setQ(e.target.value)}
              maxLength={200}
            />
            {q && (
              <button
                type="button"
                aria-label="Effacer la recherche"
                className="absolute right-2 top-1/2 -translate-y-1/2 rounded-md bg-transparent p-1 text-slate-400 shadow-none hover:bg-slate-100 hover:text-ink dark:bg-transparent dark:text-[#6f8980] dark:hover:bg-[#1b2b25] dark:hover:text-ink-dark"
                onClick={() => setQ("")}
              >
                <XIcon size={13} />
              </button>
            )}
          </div>
        </div>
        <div className="flex flex-wrap items-end gap-3 border-t border-slate-100 pt-3 text-sm dark:border-[#1c2c27]">
          {!citationRanked && (
          <label className="flex flex-col gap-1 text-xs font-medium text-slate-500 dark:text-[#8ea59d]">Accès
            <select value={access} onChange={(e) => setAccess(e.target.value)}>
              <option value="">Tous</option>
              {Object.entries(accessOptions).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select>
          </label>
          )}
          <label className="flex flex-col gap-1 text-xs font-medium text-slate-500 dark:text-[#8ea59d]">Fiche
            <select value={fiche} onChange={(e) => setFiche(e.target.value as "" | "yes" | "no")}>
              <option value="">Toutes</option><option value="yes">Avec fiche</option><option value="no">Sans fiche</option>
            </select>
          </label>
          <label className="flex flex-col gap-1 text-xs font-medium text-slate-500 dark:text-[#8ea59d]" title={keywordHint}>
            Mot-clé commun
            <select className="max-w-64" value={keyword} onChange={(e) => setKeyword(e.target.value)}
                    disabled={keywordOptions.length === 0}>
              <option value="">
                {data && !data.keywords_available ? "Indisponibles" : keywordOptions.length ? "Tous" : "Aucun en commun"}
              </option>
              {keywordOptions.map((k) => <option key={k.keyword} value={k.keyword}>{k.keyword} ({k.count})</option>)}
            </select>
          </label>
          <label className="flex flex-col gap-1 text-xs font-medium text-slate-500 dark:text-[#8ea59d]">Année de
            <input type="number" className="w-24" placeholder={String(data?.years?.[0] ?? "")} value={yearMin}
                   onChange={(e) => setYearMin(e.target.value)} />
          </label>
          <label className="flex flex-col gap-1 text-xs font-medium text-slate-500 dark:text-[#8ea59d]">à
            <input type="number" className="w-24" placeholder={String(data?.years?.[1] ?? "")} value={yearMax}
                   onChange={(e) => setYearMax(e.target.value)} />
          </label>
          {filtered && (
            <button
              type="button"
              className="link pb-2 text-xs"
              onClick={() => { setAccess(""); setFiche(""); setYearMin(""); setYearMax(""); setKeyword(""); setQ(""); }}
            >
              Effacer les filtres
            </button>
          )}
          {data && (
            <span className="ml-auto rounded-full bg-slate-100 px-3 py-1.5 text-xs text-slate-600 dark:bg-[#16231e] dark:text-[#9cb6ad]">
              <b className="font-semibold text-ink tabular-nums dark:text-ink-dark">{data.total}</b> sur {data.session_total} articles ·{" "}
              <span className="font-medium text-brand-700 dark:text-brand-300">{data.with_fiche}</span> avec fiche
            </span>
          )}
        </div>
      </div>

      {loading && <Loading what="Chargement des articles" />}
      {error && <ErrorBox error={error} />}
      {data && data.total === 0 && <div className="box">Aucun article ne correspond à ces filtres.</div>}
      {data && data.total > 0 && (
        <>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th className="w-10">
                    <input type="checkbox" checked={allOnPage}
                      ref={(el) => { if (el) el.indeterminate = selectedOnPage > 0 && !allOnPage; }}
                      aria-label={clearPage ? "Désélectionner les articles de cette page" : "Sélectionner les articles de cette page"}
                      title={clearPage ? "Décocher les articles de cette page" : `Sélectionner jusqu’à ${MAX_SELECTION} articles`}
                      onChange={togglePage} disabled={!selectedOnPage && count >= MAX_SELECTION} />
                  </th>
                  <th className="w-12">#</th>
                  <th>Article</th>
                  <th className="w-20">Année</th>
                  {!citationRanked && <th className="w-40">Accès</th>}
                  <th className="w-28 text-right">Citations</th>
                </tr>
              </thead>
              <tbody>
                {data.items.map((p) => (
                  <tr key={p.openalex_id} className="group transition hover:bg-brand-50/45 dark:hover:bg-[#172520]">
                    <td>
                      <input type="checkbox" aria-label={`Sélectionner : ${p.title}`} checked={Boolean(picked[p.openalex_id])}
                        onChange={() => toggle(p)} disabled={!picked[p.openalex_id] && count >= MAX_SELECTION} />
                    </td>
                    <td className="tabular-nums text-slate-400 dark:text-[#688178]">{p.rank}</td>
                    <td>
                      <Link
                        to={p.openalex_id}
                        className="font-medium leading-snug text-ink transition group-hover:text-brand-700 dark:text-ink-dark dark:group-hover:text-brand-300"
                      >
                        {p.title}
                      </Link>
                      <div className="mt-1.5 flex flex-wrap items-center gap-2 text-xs text-slate-500 dark:text-[#8ea59d]">
                        {p.has_fiche ? <Badge tone="good">fiche</Badge> : <Badge>pas de fiche</Badge>}
                        {p.is_retracted && <Badge tone="bad">rétracté</Badge>}
                        {p.venue && <span className="truncate max-w-xs">{p.venue}</span>}
                        {p.doi && <span className="font-mono text-[0.7rem] text-slate-400 dark:text-[#6f8980]">{p.doi}</span>}
                      </div>
                    </td>
                    <td className="tabular-nums font-medium">{p.publication_year}</td>
                    {!citationRanked && <td><AccessBadge status={p.access_status} abstractOnly={abstractOnly} /></td>}
                    <td className="text-right font-medium tabular-nums">{p.cited_by_count.toLocaleString("fr-FR")}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="pager flex items-center justify-center gap-4 pt-1">
            <button className="ghost" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - PAGE))}>
              <ArrowLeftIcon size={14} /> Précédents
            </button>
            <span className="muted text-sm tabular-nums">{offset + 1}–{Math.min(offset + PAGE, data.total)} sur {data.total}</span>
            <button className="ghost" disabled={offset + PAGE >= data.total} onClick={() => setOffset(offset + PAGE)}>
              Suivants <ArrowRightIcon size={14} />
            </button>
          </div>
        </>
      )}
      {count > 0 && <SelectionBar sessionId={sessionId} picked={picked} clear={() => setPicked({})} />}
    </section>
  );
}
