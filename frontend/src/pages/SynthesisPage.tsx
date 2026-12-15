import { api, type Relation, type Sentence, type ThemeSynthesis } from "../api";
import { Badge, ErrorBox, KIND_LABELS, Loading, Refs } from "../components";
import { useApi } from "../useApi";

// Session pilote : ses résultats ont été audités (docs/J3_rapport.md) ; les autres sessions ne le sont pas.
const PILOT_SESSION = "20261207T192859Z-f44a6e";

function Sentences({ title, items, showPapers = false }: { title: string; items: Sentence[]; showPapers?: boolean }) {
  if (!items.length) return null;
  return (
    <>
      <h4>{title}</h4>
      <ul>
        {items.map((s, i) => (
          <li key={i}>
            {s.text} {showPapers && <span className="muted small">({s.n_papers} articles)</span>} <Refs ids={s.claim_ids} />
          </li>
        ))}
      </ul>
    </>
  );
}

function RelationCard({ r }: { r: Relation }) {
  return (
    <div className={`relation ${r.kind}`}>
      <p>
        <Badge tone={r.kind === "contradiction" ? "bad" : "warn"}>{r.kind}</Badge> <strong>{r.topic}</strong>
        {r.origin === "cross" && <span className="muted small"> · trouvée entre thèmes</span>}
      </p>
      <p className="small">Côté A : <Refs ids={r.side_a} /> · Côté B : <Refs ids={r.side_b} /></p>
      <p>{r.explanation}</p>
      <p className="small"><strong>Conditions de comparabilité :</strong> {r.conditions || "non précisées"}</p>
      <p className="small muted">Validation indépendante : {r.validation} — {r.validator_note}</p>
    </div>
  );
}

function Theme({ t, n }: { t: ThemeSynthesis; n: number }) {
  const evidence = Object.entries(t.evidence).map(([k, v]) => `${v} ${KIND_LABELS[k] ?? k}`).join(", ");
  return (
    <article className="card">
      <h3>{n}. {t.theme.label}</h3>
      <p className="muted"><em>{t.theme.definition}</em></p>
      <p className="small">{t.n_papers} articles · {evidence}</p>
      {!t.evidence.result && (
        <p className="warn-text small">Ce thème ne repose sur aucun résultat rapporté : uniquement des jugements, des
          anticipations ou des descriptions.</p>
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
  const { data, error, loading } = useApi(() => api.synthesis(sessionId), [sessionId]);
  if (loading) return <Loading what="Chargement de la synthèse" />;
  if (error) return <ErrorBox error={error} />;
  const s = data!.synthesis;
  const cov = data!.coverage ?? [];
  const cited = cov.filter((r) => r.status === "cité");
  return (
    <section className="space-y-4">
      <p className="muted small">
        {s.version} · fiches {s.fiches_version} · rédaction {s.writer_model} · validation {s.validator_model} ·{" "}
        {new Date(s.generated_at).toLocaleString("fr-FR")}
      </p>
      <div className="box warn">
        {sessionId === PILOT_SESSION
          ? "Synthèse non validée : le critère T03 n'est pas atteint (fidélité 16/20 pour un seuil de 18, aucune divergence conservée)."
          : "Synthèse produite automatiquement et non auditée : aucune personne n'a vérifié ses phrases."}{" "}
        Chaque phrase renvoie aux affirmations des fiches (identifiants <code>article#rang</code>).
      </div>
      {cov.length > 0 && (
        <details className="box [&_table]:mt-3">
          <summary>Couverture : <strong>{cited.length} articles cités sur {cov.length}</strong></summary>
          <table>
            <thead><tr><th>Article</th><th>Affirmations</th><th>Citées</th><th>Statut</th></tr></thead>
            <tbody>{cov.map((r) => (
              <tr key={r.paper_id}><td><code>{r.paper_id}</code></td><td>{r.claims}</td><td>{r.cited}</td>
                <td>{r.status}{r.reason && <span className="muted small"> : {r.reason}</span>}</td></tr>
            ))}</tbody>
          </table>
        </details>
      )}
      {s.themes.length === 0 && (
        <div className="box" role="status">
          <strong>Aucun thème commun à au moins deux articles.</strong>
          <p>
            Un thème n'est gardé que si plusieurs articles en parlent. Avec peu de fiches, ou des articles sur des
            sujets très différents, il n'y en a aucun. Générez plus de fiches (onglet « Traitements », jusqu'à 20),
            ou lancez une recherche plus précise, puis relancez la synthèse.
          </p>
        </div>
      )}
      {s.themes.map((t, i) => <Theme key={t.theme.theme_id} t={t} n={i + 1} />)}
      {s.cross_relations.length > 0 && (
        <article className="card"><h3>Tensions entre thèmes</h3>{s.cross_relations.map((r, i) => <RelationCard key={i} r={r} />)}</article>
      )}
    </section>
  );
}
