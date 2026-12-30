import { useAdmin } from "../role";
import { Link } from "react-router-dom";
import { api, type Relation, type Sentence, type ThemeSynthesis } from "../api";
import { Badge, ErrorBox, KIND_LABELS, Loading, Refs } from "../components";
import { AlertTriangleIcon, ChevronDownIcon, InfoIcon, SparklesIcon } from "../icons";
import { useApi } from "../useApi";

// Session pilote : ses résultats ont été audités (docs/J3_rapport.md) ; les autres sessions ne le sont pas.
const PILOT_SESSION = "20261207T192859Z-f44a6e";

function Sentences({ title, items, showPapers = false }: { title: string; items: Sentence[]; showPapers?: boolean }) {
  const admin = useAdmin();
  if (!items.length) return null;
  return (
    <>
      <h4>{title}</h4>
      <ul className="space-y-2 text-sm leading-relaxed text-ink/90 dark:text-ink-dark/90">
        {items.map((s, i) => (
          <li key={i}>
            {s.text}{" "}
            {showPapers && <span className="muted text-xs">({s.n_papers} articles)</span>}{" "}
            {admin && <Refs ids={s.claim_ids} />}
            {s.sources && Object.keys(s.sources).length > 0 && (
              <details className="mt-1 text-sm">
                <summary className="cursor-pointer text-brand-700 dark:text-brand-300">Voir les extraits des résumés</summary>
                {Object.entries(s.sources).map(([id, quotes]) => (
                  <div key={id} className="my-2 border-l-2 border-brand-300 pl-3">
                    <span className="font-medium">{s.source_titles?.[id]}</span>{" "}
                    {admin && <Refs ids={[id]} />}
                    {quotes.map((q, j) => <blockquote key={j} className="mt-1 italic">« {q} »</blockquote>)}
                  </div>
                ))}
              </details>
            )}
          </li>
        ))}
      </ul>
    </>
  );
}

function RelationCard({ r }: { r: Relation }) {
  const admin = useAdmin();
  return (
    <div className={`relation ${r.kind}`}>
      <p className="flex flex-wrap items-center gap-2">
        <Badge tone={r.kind === "contradiction" ? "bad" : "warn"}>{r.kind}</Badge>
        <strong className="font-semibold text-ink dark:text-ink-dark">{r.topic}</strong>
        {r.origin === "cross" && <span className="muted text-xs">· trouvée entre thèmes</span>}
      </p>
      {admin && <p className="small mt-2">
        <span className="font-medium">Côté A :</span> <Refs ids={r.side_a} />{" "}
        <span className="muted mx-1">·</span>
        <span className="font-medium">Côté B :</span> <Refs ids={r.side_b} />
      </p>}
      <p className="mt-1.5 leading-relaxed">{r.explanation}</p>
      <p className="small mt-1.5"><strong>Conditions de comparabilité :</strong> {r.conditions || "non précisées"}</p>
      {admin && <p className="muted text-xs">Validation indépendante : {r.validation} — {r.validator_note}</p>}
    </div>
  );
}

function Theme({ t, n }: { t: ThemeSynthesis; n: number }) {
  const evidence = Object.entries(t.evidence).map(([k, v]) => `${v} ${KIND_LABELS[k] ?? k}`);
  return (
    <article className="card">
      <div className="flex items-start gap-3 border-b border-slate-100 pb-3.5 dark:border-[#1e2f29]">
        <span className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-brand-700 text-xs font-semibold text-white dark:bg-brand-500/20 dark:text-brand-300 dark:ring-1 dark:ring-brand-400/35">
          {n}
        </span>
        <div className="min-w-0 flex-1">
          <h3>{t.theme.label}</h3>
          <p className="muted mt-1 text-sm italic">{t.theme.definition}</p>
          <div className="mt-2 flex flex-wrap items-center gap-1.5">
            <Badge tone="brand">{t.n_papers} article{t.n_papers > 1 ? "s" : ""}</Badge>
            {evidence.map((e) => <Badge key={e}>{e}</Badge>)}
          </div>
        </div>
      </div>
      {!t.evidence.result && (
        <p className="muted mt-3 flex items-start gap-2 text-sm">
          <InfoIcon size={15} className="mt-0.5 shrink-0" />
          Les extraits retenus ici décrivent les travaux ou le point de vue des auteurs.
          Aucun ne présente de résultat d’étude. Les articles peuvent en contenir ailleurs.
        </p>
      )}
      <Sentences title="Synthèse" items={t.summary} />
      <Sentences title="Points partagés" items={t.shared_points} showPapers />
      {t.relations.length > 0 && (<><h4>Divergences et nuances</h4>{t.relations.map((r, i) => <RelationCard key={i} r={r} />)}</>)}
      <Sentences title="Lacunes" items={t.gaps} />
      <Sentences title="Autres apports d'articles" items={t.contributions ?? []} />
    </article>
  );
}

export default function SynthesisPage({ sessionId }: { sessionId: string }) {
  const admin = useAdmin();
  const { data, error, loading } = useApi(() => api.synthesis(sessionId), [sessionId]);
  const titles = useApi(() => api.papers(sessionId, { limit: 500 }), [sessionId]);
  if (loading) return <Loading what="Chargement de la synthèse" />;
  if (error?.status === 404)
    return (
      <div className="box flex items-start gap-3" role="status">
        <SparklesIcon size={18} className="mt-0.5 text-brand-600 dark:text-brand-400" />
        <div>
          <strong>La synthèse de cette étude n’est pas encore disponible.</strong>
          {admin ? <p className="muted mt-1">
            Dans l'onglet <Link to={`/sessions/${sessionId}/papers`}>« Fiches »</Link>, cochez de 2 à 20 articles,
            puis cliquez sur « Générer la synthèse ». Les fiches manquantes sont générées d'abord.
          </p> : <p className="mt-2"><Link to={`/sessions/${sessionId}/papers`}>Consulter les fiches de lecture</Link></p>}
        </div>
      </div>
    );
  if (error) return <ErrorBox error={error} />;
  const s = data!.synthesis;
  const byId = Object.fromEntries((titles.data?.items ?? []).map((p) => [p.openalex_id, p.title]));
  const chosen = s.selected_paper_ids ?? [];
  const cov = data!.coverage ?? [];
  const cited = cov.filter((r) => r.status === "cité");
  return (
    <section className="space-y-4">
      {admin ? <div className="flex flex-wrap items-center gap-2 text-xs text-slate-500 dark:text-[#8ea59d]">
        <Badge>{s.version}</Badge>
        <span>fiches {s.fiches_version}</span>
        <span>· rédaction {s.writer_model}</span>
        <span>· validation {s.validator_model}</span>
        <span>· {new Date(s.generated_at).toLocaleString("fr-FR")}</span>
      </div> : <div>
        <h1>Synthèse de l’étude</h1>
        <p className="muted mt-2 text-sm">{s.themes.length} thème{s.themes.length !== 1 && "s"}
          {cov.length > 0 && ` · ${cited.length} articles cités`} · Un point partagé par plusieurs articles ne garantit pas un consensus scientifique.</p>
      </div>}
      {chosen.length > 0 && (
        <details className="group box" open={admin && chosen.length <= 6}>
          <summary className="flex items-center justify-between gap-3">
            <span>
              Synthèse des <strong className="text-ink dark:text-ink-dark">{chosen.length} articles sélectionnés</strong>
            </span>
            <ChevronDownIcon size={16} className="text-slate-400 transition group-open:rotate-180 dark:text-[#6f8980]" />
          </summary>
          <ul className="mt-2 space-y-1 text-sm">
            {chosen.map((id) => (
              <li key={id}><Link to={`/sessions/${sessionId}/papers/${id}`}>{byId[id] ?? id}</Link></li>
            ))}
          </ul>
        </details>
      )}
      {sessionId === PILOT_SESSION && (
        <div className="box warn flex items-start gap-2.5">
          <AlertTriangleIcon size={17} className="mt-0.5 text-amber-600 dark:text-amber-400" />
          <span>Cette synthèse n’a pas atteint le seuil de validation. Vérifiez les conclusions dans les articles cités.</span>
        </div>
      )}
      {admin && cov.length > 0 && (
        <details className="group box [&_table]:mt-3">
          <summary className="flex items-center justify-between gap-3">
            <span>
              Couverture : <strong className="text-ink dark:text-ink-dark">{cited.length} articles cités sur {cov.length}</strong>
            </span>
            <ChevronDownIcon size={16} className="text-slate-400 transition group-open:rotate-180 dark:text-[#6f8980]" />
          </summary>
          <div className="overflow-x-auto">
            <table>
              <thead><tr><th>Article</th><th>Affirmations</th><th>Citées</th><th>Statut</th></tr></thead>
              <tbody>{cov.map((r) => (
                <tr key={r.paper_id}>
                  <td><code className="ref">{r.paper_id}</code></td>
                  <td className="tabular-nums">{r.claims}</td>
                  <td className="tabular-nums">{r.cited}</td>
                  <td>
                    <Badge tone={r.status === "cité" ? "good" : "neutral"}>{r.status}</Badge>
                    {r.reason && <span className="muted ml-1.5 text-xs">: {r.reason}</span>}
                  </td>
                </tr>
              ))}</tbody>
            </table>
          </div>
        </details>
      )}
      {s.themes.length === 0 && (
        <div className="box flex items-start gap-3" role="status">
          <InfoIcon size={18} className="mt-0.5 text-brand-600 dark:text-brand-400" />
          <div>
            <strong>Aucun thème commun à au moins deux articles.</strong>
            <p className="muted mt-1">
              Un thème n'est gardé que si plusieurs articles en parlent. Avec peu d'articles, ou des articles sur
              des sujets très différents, il n'y en a aucun.
            </p>
          </div>
        </div>
      )}
      {s.themes.map((t, i) => <Theme key={t.theme.theme_id} t={t} n={i + 1} />)}
      {s.cross_relations.length > 0 && (
        <article className="card">
          <h3>Tensions entre thèmes</h3>
          {s.cross_relations.map((r, i) => <RelationCard key={i} r={r} />)}
        </article>
      )}
    </section>
  );
}
