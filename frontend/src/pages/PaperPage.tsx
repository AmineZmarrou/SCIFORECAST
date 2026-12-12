import { Link, useParams } from "react-router-dom";
import { api, type Claim } from "../api";
import { AccessBadge, Badge, ErrorBox, KindBadge, Loading, Refs } from "../components";
import { useApi } from "../useApi";

function ClaimItem({ c }: { c: Claim }) {
  return (
    <li className="claim">
      <p>{c.statement} <KindBadge kind={c.kind} /> {c.repaired_from && <Badge>complété</Badge>}</p>
      {c.quotes.map((q, i) => <blockquote key={i}>« {q} »</blockquote>)}
      <Refs ids={c.chunk_ids} />
    </li>
  );
}

function Field({ label, items }: { label: string; items: (Claim | null)[] }) {
  const list = items.filter((x): x is Claim => x !== null);
  return (
    <div className="field">
      <h3>{label}</h3>
      {list.length ? <ul>{list.map((c, i) => <ClaimItem key={i} c={c} />)}</ul> : <p className="muted">non disponible</p>}
    </div>
  );
}

export default function PaperPage({ sessionId }: { sessionId: string }) {
  const { paperId = "" } = useParams();
  const { data, error, loading } = useApi(() => api.analysis(paperId, sessionId), [paperId, sessionId]);
  if (loading) return <Loading what="Chargement de la fiche" />;
  if (error) return <ErrorBox error={error} />;
  const f = data!.fiche;
  return (
    <section>
      <p><Link to={`/sessions/${sessionId}/papers`}>← Retour aux articles</Link></p>
      {!f ? (
        <div className="box">Aucune fiche générée pour cet article dans cette session.</div>
      ) : (
        <>
          <h1>{f.title}</h1>
          <p className="muted">
            {f.authors.slice(0, 6).join(", ")}{f.authors.length > 6 && " et al."} ({f.year}) · {f.venue ?? "revue non disponible"}
            {f.doi && <> · <a href={`https://doi.org/${f.doi}`} target="_blank" rel="noreferrer">{f.doi}</a></>}
          </p>
          <p><AccessBadge status={f.access_status} /> Contenu analysé : <strong>{f.content_level}</strong></p>
          {f.warning && <div className="box warn">{f.warning}</div>}
          <Field label="Objectif" items={[f.content.objective]} />
          <Field label="Méthode" items={[f.content.method]} />
          <Field label="Données / contexte" items={[f.content.data_context]} />
          <Field label="Résultats" items={f.content.results} />
          <Field label="Limites" items={f.content.limitations} />
          <Field label="Perspectives (attribuées aux auteurs)" items={f.content.perspectives} />
          <p className="muted small">
            Version {data!.fiches_version} · rédaction {f.model} ({f.prompt_version}) · relecture {f.critic_model ?? "aucune"}.
            Chaque citation a été retrouvée dans le texte source par le code.
          </p>
        </>
      )}
    </section>
  );
}
