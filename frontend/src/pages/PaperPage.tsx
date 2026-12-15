import { Link, useParams } from "react-router-dom";
import { api, type Claim, type Rejection } from "../api";
import { AccessBadge, Badge, ErrorBox, KindBadge, Loading, Refs } from "../components";
import { useApi } from "../useApi";

const FIELDS: { key: string; label: string; single?: boolean }[] = [
  { key: "objective", label: "Objectif", single: true },
  { key: "method", label: "Méthode", single: true },
  { key: "data_context", label: "Données / contexte", single: true },
  { key: "results", label: "Résultats" },
  { key: "limitations", label: "Limites" },
  { key: "perspectives", label: "Perspectives (attribuées aux auteurs)" },
];

// Pourquoi un champ est vide : rien n'a été proposé par le modèle, ou tout ce qui l'a été a été rejeté par les
// contrôles (citation introuvable dans le texte, relecture indépendante). Une affirmation non vérifiée n'est
// jamais affichée.
function reasonLabel(reason: string): string {
  if (reason.startsWith("relecture")) return "rejetée par la relecture indépendante (fidélité à la citation)";
  if (reason.includes("non contiguë")) return "citation non contiguë (coupée par « … »)";
  if (reason.includes("introuvable")) return "citation introuvable dans le texte";
  if (reason.includes("identifiant")) return "fragment cité inconnu";
  if (reason.startsWith("format invalide")) return "réponse du modèle mal formée (trop de citations ou champ invalide)";
  return reason.split(" — ")[0].slice(0, 90);
}

function ClaimItem({ c }: { c: Claim }) {
  return (
    <li className="claim list-none rounded-xl border border-slate-100 bg-slate-50/60 p-4">
      <p className="text-slate-800">
        {c.statement} <KindBadge kind={c.kind} /> {c.repaired_from && <Badge>complété</Badge>}
      </p>
      {c.quotes.map((q, i) => <blockquote key={i}>« {q} »</blockquote>)}
      <Refs ids={c.chunk_ids} />
    </li>
  );
}

function Field({ label, items, rejected }: { label: string; items: Claim[]; rejected: Rejection[] }) {
  return (
    <div className="field card">
      <div className="flex items-baseline justify-between gap-3">
        <h3>{label}</h3>
        <span className="text-xs text-slate-400">
          {items.length} affirmation{items.length > 1 ? "s" : ""} vérifiée{items.length > 1 ? "s" : ""}
          {rejected.length > 0 && ` · ${rejected.length} rejetée${rejected.length > 1 ? "s" : ""}`}
        </span>
      </div>
      {items.length > 0 && <ul className="mt-3 space-y-3 pl-0">{items.map((c, i) => <ClaimItem key={i} c={c} />)}</ul>}
      {rejected.length > 0 && items.length === 0 && (
        <p className="mt-2 text-sm text-slate-500">
          Le modèle a proposé {rejected.length} affirmation{rejected.length > 1 ? "s" : ""}, non conservée
          {rejected.length > 1 ? "s" : ""} : {[...new Set(rejected.map((r) => reasonLabel(r.reason)))].join(" ; ")}.
        </p>
      )}
    </div>
  );
}

export default function PaperPage({ sessionId }: { sessionId: string }) {
  const { paperId = "" } = useParams();
  const { data, error, loading } = useApi(() => api.analysis(paperId, sessionId), [paperId, sessionId]);
  if (loading) return <Loading what="Chargement de la fiche" />;
  if (error) return <ErrorBox error={error} />;
  const f = data!.fiche;
  const back = <Link to={`/sessions/${sessionId}/papers`} className="text-sm">← Retour aux articles</Link>;
  if (!f)
    return (
      <section className="space-y-4">
        {back}
        <div className="box">
          <strong>Aucune fiche pour cet article.</strong>
          <p className="mt-1 text-slate-600">
            Les fiches ne sont générées que pour une partie des articles (au plus 20 par traitement, quotas gratuits
            du LLM), en priorité ceux dont le texte intégral est disponible. Lancez « Fiches » dans l'onglet
            « Traitements » pour en générer d'autres.
          </p>
        </div>
      </section>
    );

  const content = f.content as unknown as Record<string, Claim | Claim[] | null>;
  const rejectedFor = (key: string) => (f.unsupported ?? []).filter((r) => r.field === key);
  const shown = FIELDS.map((x) => {
    const v = content[x.key];
    return { ...x, items: (Array.isArray(v) ? v : v ? [v] : []) as Claim[], rejected: rejectedFor(x.key) };
  });
  const filled = shown.filter((x) => x.items.length > 0);
  const empty = shown.filter((x) => x.items.length === 0);
  const total = filled.reduce((n, x) => n + x.items.length, 0);

  return (
    <section className="space-y-5">
      {back}
      <div className="card">
        <div className="flex flex-wrap gap-2">
          <AccessBadge status={f.access_status} />
          <Badge>{f.content_level === "full_text" ? "texte intégral analysé" : "résumé analysé"}</Badge>
          <Badge tone="good">{total} affirmation{total > 1 ? "s" : ""} vérifiée{total > 1 ? "s" : ""}</Badge>
        </div>
        <h1 className="mt-3">{f.title}</h1>
        <p className="mt-2 text-sm text-slate-500">
          {f.authors.slice(0, 6).join(", ")}{f.authors.length > 6 && " et al."} ({f.year}) · {f.venue ?? "revue non disponible"}
          {f.doi && <> · <a href={`https://doi.org/${f.doi}`} target="_blank" rel="noreferrer">{f.doi}</a></>}
        </p>
        {f.warning && <div className="box warn">{f.warning}</div>}
      </div>

      {filled.map((x) => <Field key={x.key} label={x.label} items={x.items} rejected={x.rejected} />)}

      {empty.length > 0 && (
        <div className="rounded-2xl border border-dashed border-slate-300 bg-white/60 p-5 text-sm">
          <p className="font-medium text-slate-700">Non renseigné : {empty.map((x) => x.label.split(" (")[0]).join(", ")}</p>
          <p className="mt-1 text-slate-500">
            Un champ n'est rempli que par des affirmations dont la citation a été retrouvée dans le texte et validée
            par la relecture. Il est vide quand l'article ne le dit pas dans les passages analysés, ou quand ce que
            le modèle a proposé n'a pas passé ces contrôles. Rien n'est inventé pour le remplir.
          </p>
          <ul className="mt-2 text-slate-500">
            {empty.map((x) => (
              <li key={x.key}>
                <b className="font-medium text-slate-600">{x.label.split(" (")[0]}</b> :{" "}
                {x.rejected.length
                  ? `${x.rejected.length} proposée${x.rejected.length > 1 ? "s" : ""}, rejetée${x.rejected.length > 1 ? "s" : ""} (${
                    [...new Set(x.rejected.map((r) => reasonLabel(r.reason)))].join(" ; ")})`
                  : "rien trouvé dans les passages analysés"}
              </li>
            ))}
          </ul>
        </div>
      )}

      <p className="text-xs text-slate-400">
        Version {data!.fiches_version} · rédaction {f.model} ({f.prompt_version}) · relecture {f.critic_model ?? "aucune"}.
        Chaque citation a été retrouvée dans le texte source par le code.
      </p>
    </section>
  );
}
