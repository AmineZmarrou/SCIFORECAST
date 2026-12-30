import { useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";
import { Badge, ErrorBox, Loading } from "../components";
import { ArrowRightIcon, BookOpenIcon } from "../icons";
import { useApi } from "../useApi";

export default function ReadingList({ sessionId }: { sessionId: string }) {
  const [search, setSearch] = useState("");
  const [onlyFiches, setOnlyFiches] = useState(false);
  const [offset, setOffset] = useState(0);
  const { data, loading, error } = useApi(() => api.papers(sessionId, { limit: 500 }), [sessionId]);
  if (loading) return <Loading what="Chargement des fiches" />;
  if (error) return <ErrorBox error={error} />;
  const articles = (data?.items ?? []).filter(p => (!onlyFiches || p.has_fiche) &&
    [p.title, ...(p.authors ?? [])].join(" ").toLowerCase().includes(search.trim().toLowerCase()))
    .sort((a, b) => Number(b.has_fiche) - Number(a.has_fiche));
  const count = data?.with_fiche ?? 0;
  return <section>
    <div className="mb-5 flex flex-wrap items-center justify-between gap-4">
      <div>
        <h1>Fiches de lecture</h1>
        <p className="muted mt-1 text-sm">{count} fiche{count !== 1 && "s"} sur {data?.total} articles. Cliquez sur un titre pour lire le détail.</p>
      </div>
      <div className="flex flex-wrap items-center gap-4">
        <input type="search" className="w-full sm:w-64" placeholder="Rechercher un titre, un auteur…" aria-label="Titre ou auteur"
          value={search} onChange={e => { setSearch(e.target.value); setOffset(0); }} />
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={onlyFiches}
          onChange={e => { setOnlyFiches(e.target.checked); setOffset(0); }} /> Avec fiche uniquement</label>
      </div>
    </div>
    {!articles.length && <p role="status" className="box">{!data?.total ? "Cette étude ne contient aucun article." :
      "Aucun article ne correspond à ces critères."}</p>}
    <div className="grid gap-4 md:grid-cols-2">
      {articles.slice(offset, offset + 12).map(p => <Link key={p.openalex_id} to={p.openalex_id}
        className="card group flex min-w-0 flex-col gap-3 hover:border-brand-300">
        <div className="muted flex items-center gap-3 text-xs">
          <Badge tone={p.has_fiche ? "brand" : "neutral"}><BookOpenIcon size={13} />{p.has_fiche ? "Fiche de lecture" : "Résumé"}</Badge>
          {p.publication_year}
          {p.is_retracted && <Badge tone="bad">Article rétracté</Badge>}
          <ArrowRightIcon className="ml-auto transition group-hover:translate-x-1" size={17} />
        </div>
        <h3 className="leading-snug break-words">{p.title}</h3>
        <p className="muted mt-auto text-sm">{p.authors?.slice(0, 3).join(", ")}{(p.authors?.length ?? 0) > 3 && " et al."}</p>
      </Link>)}
    </div>
    {articles.length > 12 && <div className="mt-6 flex items-center justify-center gap-4 text-sm">
      <button className="ghost" disabled={!offset} onClick={() => { setOffset(offset - 12); window.scrollTo(0, 0); }}>Précédent</button>
      {offset / 12 + 1} / {Math.ceil(articles.length / 12)}
      <button disabled={offset + 12 >= articles.length} onClick={() => { setOffset(offset + 12); window.scrollTo(0, 0); }}>Suivant</button>
    </div>}
  </section>;
}
