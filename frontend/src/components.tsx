import type { ReactNode } from "react";
import { ApiError } from "./api";
import { AlertCircleIcon } from "./icons";

export const ACCESS_LABELS: Record<string, string> = {
  full_text: "Texte intégral",
  abstract_only: "Résumé seul",
  metadata_only: "Métadonnées seules",
  retrieval_failed: "Échec de récupération",
};

export const KIND_LABELS: Record<string, string> = {
  result: "résultat",
  opinion: "opinion",
  prediction: "prédiction",
  description: "description",
};

export function Loading({ what = "Chargement" }: { what?: string }) {
  return (
    <div className="muted flex items-center gap-3 py-10 text-sm" role="status">
      <span className="h-5 w-5 animate-spin rounded-full border-2 border-slate-300 border-t-brand-600 dark:border-[#2a3f37] dark:border-t-brand-400" />
      <span>{what}…</span>
    </div>
  );
}

export function ErrorBox({ error }: { error: ApiError }) {
  const hint =
    error.status === 401
      ? "Jeton refusé : saisissez le jeton SCIFORECAST_API_TOKEN en haut de la page."
      : error.status === 404
        ? "Ce résultat n'a pas encore été produit pour cette session. Lancez les étapes nécessaires depuis l'onglet « Traitements » (ingestion, puis fiches, puis synthèse)."
        : error.status === 0
          ? ""
          : `Erreur ${error.status}.`;
  return (
    <div className="box error flex items-start gap-3" role="alert">
      <AlertCircleIcon size={18} className="mt-0.5 text-rose-600 dark:text-rose-400" />
      <div className="space-y-1">
        <strong className="font-semibold">{error.message}</strong>
        {hint && <p className="text-rose-800/90 dark:text-rose-200/85">{hint}</p>}
      </div>
    </div>
  );
}

export function Badge({ children, tone = "neutral" }: { children: ReactNode; tone?: string }) {
  return <span className={`badge ${tone}`}>{children}</span>;
}

// Session « résumé seulement » : seul le résumé est analysé, même si un texte intégral ouvert existe.
export const ABSTRACT_SESSION_LABELS: Record<string, string> = {
  full_text: "Résumé (texte ouvert non téléchargé)",
  abstract_only: "Résumé",
};

export function AccessBadge({ status, abstractOnly = false }: { status: string; abstractOnly?: boolean }) {
  const labels = abstractOnly ? { ...ACCESS_LABELS, ...ABSTRACT_SESSION_LABELS } : ACCESS_LABELS;
  const tone = abstractOnly ? (status in ABSTRACT_SESSION_LABELS ? "warn" : "neutral")
    : status === "full_text" ? "good" : status === "abstract_only" ? "warn" : "neutral";
  return <Badge tone={tone}>{labels[status] ?? status}</Badge>;
}

export function KindBadge({ kind }: { kind: string }) {
  return <Badge tone={`kind-${kind}`}>{KIND_LABELS[kind] ?? kind}</Badge>;
}

export function ClaimRef({ id }: { id: string }) {
  return <code className="ref">{id}</code>;
}

export function Refs({ ids }: { ids: string[] }) {
  return (
    <span className="refs">
      {ids.map((id) => (
        <ClaimRef key={id} id={id} />
      ))}
    </span>
  );
}

export function StatCard({
  label,
  value,
  hint,
  accent = "brand",
}: {
  label: string;
  value: ReactNode;
  hint?: string;
  accent?: "brand" | "amber" | "neutral";
}) {
  const bar =
    accent === "amber"
      ? "bg-accent-500 dark:bg-accent-400"
      : accent === "neutral"
        ? "bg-slate-300 dark:bg-[#354f46]"
        : "bg-brand-600 dark:bg-brand-400";
  return (
    <div className="stat-card">
      <span className={`absolute inset-y-0 left-0 w-1 ${bar}`} aria-hidden="true" />
      <p className="text-[0.7rem] font-semibold uppercase tracking-wider text-slate-500 dark:text-emerald-200/60">
        {label}
      </p>
      <p className="mt-1.5 text-2xl font-semibold tracking-tight text-ink tabular-nums dark:text-ink-dark">
        {value}
      </p>
      {hint && <p className="mt-0.5 text-xs text-slate-500 dark:text-[#8ea59d]">{hint}</p>}
    </div>
  );
}

export const pct = (v: number | null | undefined, digits = 2) =>
  v === null || v === undefined ? "—" : `${(v * 100).toFixed(digits)} %`;
