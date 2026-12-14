"""F13 : réseaux de citations et de collaboration (calcul pur, puis appel OpenAlex simulé)."""

import httpx

from sciforecast.connectors.openalex import OpenAlexClient
from sciforecast.trends.networks import analyse, build

PAPERS = [{"openalex_id": f"W{i}", "title": f"T{i}", "publication_year": 2020 + i} for i in (1, 2, 3, 4)]


def work(i, refs, authors):
    return {"id": f"https://openalex.org/W{i}", "referenced_works": [f"https://openalex.org/{r}" for r in refs],
            "authorships": [{"author": {"id": f"https://openalex.org/A{a}", "display_name": f"Auteur {a}"},
                             "countries": c} for a, c in authors]}


WORKS = [work(1, ["W2", "W9"], [(1, ["FR"]), (2, ["MA"])]),
         work(2, ["W9", "W8"], [(2, ["MA"])]),
         work(3, ["W2", "W9", "W3"], [(3, ["FR"]), (4, ["FR"])]),
         work(4, [], [(5, [])])]


def test_citation_network():
    r = analyse("S", PAPERS, WORKS, {"W9": {"title": "Socle", "year": 2016}})
    assert r.citation_edges == 2                       # W1->W2, W3->W2 (auto-citation W3->W3 ignorée)
    assert r.most_cited_in_corpus[0]["id"] == "W2" and r.most_cited_in_corpus[0]["cited_by_corpus"] == 2
    assert r.isolated_papers == 1                      # W4
    assert r.common_references[0] == {"id": "W9", "title": "Socle", "year": 2016, "cited_by_corpus": 3}
    assert r.papers_with_references == 3 and "sans références" in r.notes[0]


def test_collaboration_network():
    r = analyse("S", PAPERS, WORKS, {})
    assert r.authors == 5 and r.coauthor_edges == 2    # A1-A2, A3-A4
    assert r.collaboration_components == 3 and r.largest_component_authors == 2
    assert r.top_authors[0] == {"id": "A2", "name": "Auteur 2", "papers": 2}
    assert {c["country"]: c["papers"] for c in r.countries} == {"FR": 2, "MA": 2}
    assert abs(r.international_share - 1 / 3) < 1e-9   # seul W1 associe deux pays


def test_build_fetches_in_batches_and_titles_external_refs():
    seen = []

    def handler(req):
        seen.append(dict(req.url.params))
        if "display_name" in req.url.params["select"]:
            return httpx.Response(200, json={"meta": {"cost_usd": 0.0001}, "results": [
                {"id": "https://openalex.org/W9", "display_name": "Socle", "publication_year": 2016}]})
        return httpx.Response(200, json={"meta": {"cost_usd": 0.0001}, "results": WORKS})
    c = OpenAlexClient(transport=httpx.MockTransport(handler), sleep=lambda s: None)
    r = build(c, "S", PAPERS)
    assert seen[0]["filter"] == "openalex_id:W1|W2|W3|W4"
    assert r.common_references[0]["title"] == "Socle" and r.cost_usd > 0
