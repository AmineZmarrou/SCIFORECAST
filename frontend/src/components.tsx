import type { ReactNode } from "react";
import { ApiError } from "./api";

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
    <p className="muted flex items-center gap-2 py-6 text-sm">
      <span className="h-4 w-4 animate-spin rounded-full border-2 border-slate-300 border-t-brand-600" />
      {what}…
    </p>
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
    <div className="box error" role="alert">
      <strong>{error.message}</strong>
      {hint && <p>{hint}</p>}
    </div>
  );
}

export function Badge({ children, tone = "neutral" }: { children: ReactNode; tone?: string }) {
  return <span className={`badge ${tone}`}>{children}</span>;
}

export function AccessBadge({ status }: { status: string }) {
  const tone = status === "full_text" ? "good" : status === "abstract_only" ? "warn" : "neutral";
  return <Badge tone={tone}>{ACCESS_LABELS[status] ?? status}</Badge>;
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

export const pct = (v: number | null | undefined, digits = 2) =>
  v === null || v === undefined ? "—" : `${(v * 100).toFixed(digits)} %`;
