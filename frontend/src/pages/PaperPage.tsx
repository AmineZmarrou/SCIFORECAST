import { useAdmin } from "../role";
import { Link, useParams } from "react-router-dom";
import { api, type Claim, type PaperDetail, type Rejection } from "../api";
import { AccessBadge, Badge, ErrorBox, KindBadge, Loading, Refs } from "../components";
import { AlertTriangleIcon, ArrowLeftIcon, BookOpenIcon, CheckCircleIcon, ExternalLinkIcon, InfoIcon } from "../icons";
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
  const admin = useAdmin();
  return (
    <li className="claim list-none rounded-xl border border-slate-200/75 bg-slate-50/70 p-4 transition hover:border-brand-200/80 dark:border-[#22352e] dark:bg-[#0f1815]/85 dark:hover:border-brand-400/35">
      <p className="leading-relaxed text-ink dark:text-ink-dark">
        {c.statement}{" "}
        <span className="ml-1 inline-flex items-center gap-1 align-middle">
          <KindBadge kind={c.kind} />
          {c.repaired_from && <Badge>complété</Badge>}
        </span>
      </p>
      <details open={admin} className="mt-2 text-sm">
        <summary className="text-brand-600 dark:text-brand-300">Voir les extraits de l’article</summary>
        {c.quotes.map((q, i) => <blockquote key={i}>« {q} »</blockquote>)}
        {admin && <div className="mt-2"><Refs ids={c.chunk_ids} /></div>}
      </details>
    </li>
  );
}

function Field({ label, items, rejected }: { label: string; items: Claim[]; rejected: Rejection[] }) {
  return (
    <div className="field card">
      <div className="flex flex-wrap items-baseline justify-between gap-3 border-b border-slate-100 pb-3 dark:border-[#1e2f29]">
        <h3 className="text-brand-800 dark:text-brand-200">{label}</h3>
        <span className="text-xs text-slate-500 dark:text-[#8ea59d]">
          {items.length} affirmation{items.length > 1 ? "s" : ""} avec citation
          {rejected.length > 0 && ` · ${rejected.length} rejetée${rejected.length > 1 ? "s" : ""}`}
        </span>
      </div>
      {items.length > 0 && <ul className="mt-4 space-y-3 pl-0">{items.map((c, i) => <ClaimItem key={i} c={c} />)}</ul>}
      {rejected.length > 0 && items.length === 0 && (
        <p className="muted mt-3 text-sm">
          Le modèle a proposé {rejected.length} affirmation{rejected.length > 1 ? "s" : ""}, non conservée
          {rejected.length > 1 ? "s" : ""} : {[...new Set(rejected.map((r) => reasonLabel(r.reason)))].join(" ; ")}.
        </p>
      )}
    </div>
  );
}

function Header({ p, children }: { p: PaperDetail; children?: React.ReactNode }) {
  const authors = p.authors ?? [];
  return (
    <div className="card relative overflow-hidden">
      <div className="brand-accent-bar absolute inset-x-0 top-0 h-1" aria-hidden="true" />
      <div className="flex flex-wrap gap-2 pt-1">
        {p.cited_by_count != null && (
          <Badge tone="good">{p.cited_by_count.toLocaleString("fr-FR")} citation{p.cited_by_count > 1 ? "s" : ""}</Badge>
        )}
        {p.type && <Badge>{p.type}</Badge>}
        {p.is_retracted && <Badge tone="bad">rétracté</Badge>}
        {children}
      </div>
      <h1 className="mt-3 leading-snug">{p.title}</h1>
      <p className="muted mt-2 text-sm">
        {authors.slice(0, 6).join(", ")}{authors.length > 6 && " et al."}
        {authors.length > 0 && " "}({p.publication_year}) · {p.venue ?? "revue non disponible"}
        {p.doi && (
          <>
            {" · "}
            <a href={`https://doi.org/${p.doi}`} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 font-mono text-xs">
              {p.doi} <ExternalLinkIcon size={12} />
            </a>
          </>
        )}
      </p>
    </div>
  );
}

function Abstract({ text }: { text: string | null }) {
  return (
    <div className="card abstract">
      <h3 className="flex items-center gap-2 text-brand-800 dark:text-brand-200">
        <BookOpenIcon size={16} /> Résumé (abstract)
      </h3>
      {text
        ? <p className="mt-3 whitespace-pre-line leading-relaxed text-ink dark:text-ink-dark">{text}</p>
        : <p className="muted mt-3 text-sm">OpenAlex ne fournit pas de résumé pour cet article.</p>}
      <p className="mt-3 text-xs text-slate-400 dark:text-[#6f8980]">Source : OpenAlex, texte reçu lors de la collecte.</p>
    </div>
  );
}

export default function PaperPage({ sessionId }: { sessionId: string }) {
  const admin = useAdmin();
  const { paperId = "" } = useParams();
  const { data, error, loading } = useApi(() => api.analysis(paperId, sessionId), [paperId, sessionId]);
  if (loading) return <Loading what="Chargement de l'article" />;
  if (error) return <ErrorBox error={error} />;
  const f = data!.fiche;
  const back = (
    <Link
      to={`/sessions/${sessionId}/papers`}
      className="inline-flex items-center gap-1.5 text-sm font-medium"
    >
      <ArrowLeftIcon size={15} /> Retour aux articles
    </Link>
  );
  const paper = data!.paper;
  if (!f)
    return (
      <section className="space-y-4">
        {back}
        <Header p={paper} />
        <Abstract text={paper.abstract} />
        <div className="box flex items-start gap-3">
          <InfoIcon size={18} className="mt-0.5 text-brand-600 dark:text-brand-400" />
          <div>
            <strong>Pas encore de fiche pour cet article.</strong>
            {admin && <p className="muted mt-1">
              La fiche (objectif, méthode, résultats, limites, chaque point vérifié contre le texte) se génère dans
              l'onglet <Link to={`/sessions/${sessionId}/pipeline`}>« Traitements »</Link>, au plus 20 articles par
              traitement à cause des quotas gratuits du LLM.
            </p>}
          </div>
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
      <Header p={paper}>
        {f.content_level === "full_text" && <AccessBadge status={f.access_status} />}
        <Badge>{f.content_level === "full_text" ? "texte intégral analysé" : "résumé analysé"}</Badge>
        <Badge>{total} affirmation{total > 1 ? "s" : ""} avec citation</Badge>
        {f.critic_status === "done" && total > 0
          ? <Badge tone="good"><CheckCircleIcon size={12} /> Relecture effectuée</Badge>
          : <Badge>{!total ? "Aucune affirmation retenue" : f.critic_status === "failed"
            ? "Échec de la relecture" : "Relecture non confirmée"}</Badge>}
      </Header>
      {f.warning && (
        <div className="box warn flex items-start gap-2.5">
          <AlertTriangleIcon size={16} className="mt-0.5 text-amber-600 dark:text-amber-400" />
          <span>{f.warning}</span>
        </div>
      )}
      {admin ? <Abstract text={paper.abstract} /> :
        <details className="box"><summary>Lire le résumé original</summary><Abstract text={paper.abstract} /></details>}
      <h2 className="mb-0">Fiche de l'article</h2>

      {filled.map((x) => <Field key={x.key} label={x.label} items={x.items} rejected={admin ? x.rejected : []} />)}

      {admin && empty.length > 0 && (
        <div className="rounded-2xl border border-dashed border-slate-300 bg-white/60 p-5 text-sm dark:border-[#2a3f37] dark:bg-panel-dark/50">
          <p className="font-medium text-slate-700 dark:text-[#c7d9d2]">
            Non renseigné : {empty.map((x) => x.label.split(" (")[0]).join(", ")}
          </p>
          <p className="muted mt-1">
            Un champ n'est rempli que par des affirmations dont la citation a été retrouvée dans le texte et validée
            par la relecture. Il est vide quand l'article ne le dit pas dans les passages analysés, ou quand ce que
            le modèle a proposé n'a pas passé ces contrôles. Rien n'est inventé pour le remplir.
          </p>
          <ul className="muted mt-2">
            {empty.map((x) => (
              <li key={x.key}>
                <b className="font-medium text-slate-700 dark:text-[#c7d9d2]">{x.label.split(" (")[0]}</b> :{" "}
                {x.rejected.length
                  ? `${x.rejected.length} proposée${x.rejected.length > 1 ? "s" : ""}, rejetée${x.rejected.length > 1 ? "s" : ""} (${
                    [...new Set(x.rejected.map((r) => reasonLabel(r.reason)))].join(" ; ")})`
                  : "rien trouvé dans les passages analysés"}
              </li>
            ))}
          </ul>
        </div>
      )}

      {!admin && !total && <p className="box">Aucun point n’a pu être confirmé à partir du texte disponible.</p>}
      {admin && <p className="text-xs text-slate-400 dark:text-[#6f8980]">
        Version {data!.fiches_version} · rédaction {f.model} ({f.prompt_version}) · relecture {f.critic_model ?? "aucune"}.
        Chaque citation a été retrouvée dans le texte source par le code.
      </p>}
    </section>
  );
}
