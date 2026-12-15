import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, type PapersQuery } from "../api";
import { ACCESS_LABELS, AccessBadge, Badge, ErrorBox, Loading } from "../components";
import { useApi } from "../useApi";

const PAGE = 25;
const SORTS: { key: NonNullable<PapersQuery["sort"]>; label: string; hint: string }[] = [
  { key: "rank", label: "Pertinence", hint: "ordre de pertinence d'OpenAlex pour la requête" },
  { key: "year", label: "Année", hint: "année de publication" },
  { key: "citations", label: "Citations", hint: "nombre de citations dans OpenAlex" },
];

export default function PapersPage({ sessionId }: { sessionId: string }) {
  const [sort, setSort] = useState<NonNullable<PapersQuery["sort"]>>("rank");
  const [order, setOrder] = useState<"asc" | "desc" | undefined>(undefined);
  const [access, setAccess] = useState("");
  const [fiche, setFiche] = useState<"" | "yes" | "no">("");
  const [yearMin, setYearMin] = useState("");
  const [yearMax, setYearMax] = useState("");
  const [q, setQ] = useState("");
  const [query, setQuery] = useState("");  // recherche appliquée après une courte pause de frappe
  const [offset, setOffset] = useState(0);

  useEffect(() => { const t = setTimeout(() => setQuery(q), 300); return () => clearTimeout(t); }, [q]);
  useEffect(() => setOffset(0), [sort, order, access, fiche, yearMin, yearMax, query]);

  const params: PapersQuery = {
    sort, order, access: access || undefined, limit: PAGE, offset, q: query || undefined,
    year_min: yearMin ? Number(yearMin) : undefined, year_max: yearMax ? Number(yearMax) : undefined,
    has_fiche: fiche === "" ? undefined : fiche === "yes",
  };
  const { data, error, loading } = useApi(() => api.papers(sessionId, params), [sessionId, JSON.stringify(params)]);
  // Ordre affiché : celui demandé, sinon l'ordre par défaut du tri (plus pertinent, plus récent, plus cité).
  const effective = order ?? (sort === "rank" ? "asc" : "desc");
  const filtered = access || fiche || yearMin || yearMax || query;

  return (
    <section className="space-y-4">
      <div className="card space-y-4 p-4">
        <div className="flex flex-wrap items-center gap-3">
          <div className="inline-flex rounded-xl bg-slate-100 p-1" role="group" aria-label="Trier par">
            {SORTS.map((s) => (
              <button key={s.key} type="button" title={s.hint}
                className={`px-3 py-1.5 shadow-none ${sort === s.key
                  ? "bg-white text-slate-900 shadow-sm hover:bg-white" : "bg-transparent text-slate-600 hover:bg-white/60"}`}
                onClick={() => { setSort(s.key); setOrder(undefined); }}>
                {s.label}
              </button>
            ))}
          </div>
          <button type="button" className="ghost px-3" title="Inverser l'ordre"
                  onClick={() => setOrder(effective === "asc" ? "desc" : "asc")}>
            {sort === "rank"
              ? (effective === "asc" ? "↑ Plus pertinent d'abord" : "↓ Moins pertinent d'abord")
              : sort === "year"
                ? (effective === "desc" ? "↓ Plus récent d'abord" : "↑ Plus ancien d'abord")
                : (effective === "desc" ? "↓ Plus cité d'abord" : "↑ Moins cité d'abord")}
          </button>
          <input className="min-w-56 flex-1" placeholder="Rechercher dans les titres…" value={q}
                 onChange={(e) => setQ(e.target.value)} maxLength={200} />
        </div>
        <div className="flex flex-wrap items-end gap-3 text-sm">
          <label className="flex flex-col gap-1 text-xs font-medium text-slate-500">Accès
            <select value={access} onChange={(e) => setAccess(e.target.value)}>
              <option value="">Tous</option>
              {Object.entries(ACCESS_LABELS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select>
          </label>
          <label className="flex flex-col gap-1 text-xs font-medium text-slate-500">Fiche
            <select value={fiche} onChange={(e) => setFiche(e.target.value as "" | "yes" | "no")}>
              <option value="">Toutes</option><option value="yes">Avec fiche</option><option value="no">Sans fiche</option>
            </select>
          </label>
          <label className="flex flex-col gap-1 text-xs font-medium text-slate-500">Année de
            <input type="number" className="w-24" placeholder={String(data?.years?.[0] ?? "")} value={yearMin}
                   onChange={(e) => setYearMin(e.target.value)} />
          </label>
          <label className="flex flex-col gap-1 text-xs font-medium text-slate-500">à
            <input type="number" className="w-24" placeholder={String(data?.years?.[1] ?? "")} value={yearMax}
                   onChange={(e) => setYearMax(e.target.value)} />
          </label>
          {filtered && (
            <button type="button" className="link text-sm" onClick={() => {
              setAccess(""); setFiche(""); setYearMin(""); setYearMax(""); setQ("");
            }}>Effacer les filtres</button>
          )}
          {data && (
            <span className="ml-auto text-sm text-slate-500">
              <b className="text-slate-800">{data.total}</b> sur {data.session_total} articles ·{" "}
              {data.with_fiche} avec fiche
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
                <tr><th className="w-12">#</th><th>Article</th><th className="w-20">Année</th><th className="w-36">Accès</th>
                  <th className="w-24 text-right">Citations</th></tr>
              </thead>
              <tbody>
                {data.items.map((p) => (
                  <tr key={p.openalex_id} className="transition hover:bg-slate-50">
                    <td className="tabular-nums text-slate-400">{p.rank}</td>
                    <td>
                      <Link to={p.openalex_id} className="font-medium text-slate-900 hover:text-brand-700">{p.title}</Link>
                      <div className="mt-1 flex flex-wrap items-center gap-2 text-xs text-slate-500">
                        {p.has_fiche ? <Badge tone="good">fiche</Badge> : <Badge>pas de fiche</Badge>}
                        {p.is_retracted && <Badge tone="bad">rétracté</Badge>}
                        {p.venue && <span className="truncate">{p.venue}</span>}
                        {p.doi && <span className="font-mono">{p.doi}</span>}
                      </div>
                    </td>
                    <td className="tabular-nums">{p.publication_year}</td>
                    <td><AccessBadge status={p.access_status} /></td>
                    <td className="text-right tabular-nums">{p.cited_by_count.toLocaleString("fr-FR")}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="pager flex items-center justify-center gap-4">
            <button className="ghost" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - PAGE))}>
              ← Précédents
            </button>
            <span className="text-sm text-slate-500">{offset + 1}–{Math.min(offset + PAGE, data.total)} sur {data.total}</span>
            <button className="ghost" disabled={offset + PAGE >= data.total} onClick={() => setOffset(offset + PAGE)}>
              Suivants →
            </button>
          </div>
        </>
      )}
    </section>
  );
}
