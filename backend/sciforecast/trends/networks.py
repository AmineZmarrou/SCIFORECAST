"""Réseaux de citations et de collaboration d'une session (F13), d'après OpenAlex, sans LLM.

- Citations internes : l'article A cite l'article B si B figure dans les références d'A et que les deux sont
  dans le corpus. On rapporte les articles les plus cités par le corpus et la part d'articles isolés.
- Références communes : travaux hors corpus cités par le plus d'articles du corpus (socle commun du domaine).
- Collaboration : auteurs (identifiants OpenAlex) liés s'ils signent un même article ; composantes, auteurs les
  plus présents, pays, part d'articles qui associent plusieurs pays.

Limites : les références d'OpenAlex sont incomplètes pour certains éditeurs ; un auteur peut avoir plusieurs
identifiants ; un réseau de 50 à 100 articles décrit ce corpus, pas le domaine.
"""

from collections import Counter, defaultdict

from pydantic import BaseModel

BATCH = 50


class NetworkReport(BaseModel):
    session_id: str
    papers: int
    papers_with_references: int
    citation_edges: int
    isolated_papers: int                     # ni cité ni citant dans le corpus
    most_cited_in_corpus: list[dict]         # {"id", "title", "year", "cited_by_corpus"}
    common_references: list[dict]            # {"id", "title", "year", "cited_by_corpus"}
    authors: int
    coauthor_edges: int
    collaboration_components: int
    largest_component_authors: int
    top_authors: list[dict]                  # {"id", "name", "papers"}
    countries: list[dict]                    # {"country", "papers"}
    international_share: float | None        # articles avec au moins deux pays / articles avec pays connus
    cost_usd: float = 0.0
    notes: list[str] = []


def _short(oid: str) -> str:
    return oid.rstrip("/").rsplit("/", 1)[-1]


def fetch_works(client, ids: list[str], select: str = "id,referenced_works,authorships,publication_year") -> tuple[list[dict], float]:
    out, cost = [], 0.0
    for i in range(0, len(ids), BATCH):
        part = ids[i:i + BATCH]
        data = client._get("/works", {"filter": "openalex_id:" + "|".join(part), "select": select,
                                      "per_page": BATCH})
        out += data.get("results") or []
        cost += float((data.get("meta") or {}).get("cost_usd") or 0.0)
    return out, cost


def _components(nodes: set[str], edges: set[tuple[str, str]]) -> list[int]:
    parent = {n: n for n in nodes}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    for a, b in edges:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[ra] = rb
    return sorted(Counter(find(n) for n in nodes).values(), reverse=True)


def analyse(session_id: str, papers: list[dict], works: list[dict], titles: dict[str, dict], top: int = 10
            ) -> NetworkReport:
    """`papers` : articles de la session ; `works` : leurs notices OpenAlex ; `titles` : titre et année des
    références externes les plus citées (identifiant court -> {"title", "year"})."""
    corpus = {p["openalex_id"]: p for p in papers}
    refs = {_short(w["id"]): {_short(r) for r in w.get("referenced_works") or []} for w in works}
    edges = {(a, b) for a, rs in refs.items() if a in corpus for b in rs if b in corpus and b != a}
    cited_by = Counter(b for _, b in edges)
    touched = {a for a, _ in edges} | {b for _, b in edges}
    external = Counter(r for a, rs in refs.items() if a in corpus for r in rs if r not in corpus)

    def paper(pid, n):
        p = corpus[pid]
        return {"id": pid, "title": p.get("title"), "year": p.get("publication_year"), "cited_by_corpus": n}

    authors: dict[str, str] = {}
    paper_authors: dict[str, set[str]] = defaultdict(set)
    paper_countries: dict[str, set[str]] = defaultdict(set)
    for w in works:
        pid = _short(w["id"])
        for a in w.get("authorships") or []:
            aid = (a.get("author") or {}).get("id")
            if aid:
                aid = _short(aid)
                authors[aid] = (a.get("author") or {}).get("display_name") or aid
                paper_authors[pid].add(aid)
            for c in a.get("countries") or [i.get("country_code") for i in a.get("institutions") or []]:
                if c:
                    paper_countries[pid].add(c)
    co_edges = {tuple(sorted((x, y))) for s in paper_authors.values() for x in s for y in s if x < y}
    comps = _components(set(authors), co_edges)
    counts = Counter(a for s in paper_authors.values() for a in s)
    countries = Counter(c for s in paper_countries.values() for c in s)
    known = [s for s in paper_countries.values() if s]
    notes = []
    no_refs = sum(1 for pid in corpus if not refs.get(pid))
    if no_refs:
        notes.append(f"{no_refs} article(s) sans références dans OpenAlex : le réseau de citations est incomplet.")
    return NetworkReport(
        session_id=session_id, papers=len(corpus), papers_with_references=len(corpus) - no_refs,
        citation_edges=len(edges), isolated_papers=len(set(corpus) - touched),
        most_cited_in_corpus=[paper(pid, n) for pid, n in cited_by.most_common(top)],
        common_references=[{"id": r, "title": (titles.get(r) or {}).get("title"),
                            "year": (titles.get(r) or {}).get("year"), "cited_by_corpus": n}
                           for r, n in external.most_common(top)],
        authors=len(authors), coauthor_edges=len(co_edges), collaboration_components=len(comps),
        largest_component_authors=comps[0] if comps else 0,
        top_authors=[{"id": a, "name": authors[a], "papers": n} for a, n in counts.most_common(top)],
        countries=[{"country": c, "papers": n} for c, n in countries.most_common(top)],
        international_share=(sum(len(s) > 1 for s in known) / len(known)) if known else None, notes=notes)


def build(client, session_id: str, papers: list[dict], top: int = 10) -> NetworkReport:
    works, cost = fetch_works(client, [p["openalex_id"] for p in papers])
    first = analyse(session_id, papers, works, {}, top)
    ext_ids = [r["id"] for r in first.common_references]
    ext, cost2 = fetch_works(client, ext_ids, select="id,display_name,publication_year") if ext_ids else ([], 0.0)
    titles = {_short(w["id"]): {"title": w.get("display_name"), "year": w.get("publication_year")} for w in ext}
    report = analyse(session_id, papers, works, titles, top)
    report.cost_usd = cost + cost2
    return report
