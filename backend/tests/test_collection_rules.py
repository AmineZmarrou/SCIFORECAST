"""Règles de collecte (version 2) : résumé et citation obligatoires, classement par citations, objectif en articles
valides, progression, compatibilité avec les anciennes sessions."""

import json

import httpx
import pytest
from fastapi.testclient import TestClient

from conftest import make_work
from conftest import authenticated_app as create_app
from sciforecast.collect import collect
from sciforecast.collection_run import run_collection
from sciforecast.config import Settings
from sciforecast.connectors.openalex import OpenAlexClient, clean_text, valid_abstract
from sciforecast.models import SearchFilters
from sciforecast.relevance import mentioned_only_in_passing, required_terms

FILTERS = SearchFilters(query='"explainable AI"', year_start=2017, year_end=2025, max_results=100)


def inverted(text: str) -> dict[str, list[int]]:
    out: dict[str, list[int]] = {}
    for i, word in enumerate(text.split()):
        out.setdefault(word, []).append(i)
    return out


def page(results, next_cursor=None):
    return {"meta": {"count": len(results), "next_cursor": next_cursor, "cost_usd": 0.001}, "results": results}


def client_for(handler, **kw):
    return OpenAlexClient(transport=httpx.MockTransport(handler), sleep=lambda s: None, **kw)


def run(works, filters=FILTERS, **kw):
    with client_for(lambda req: httpx.Response(200, json=page(works))) as c:
        return collect(filters, c, **kw)


def kept(result):
    return [p.openalex_id for p in result.papers]


@pytest.mark.parametrize(("overrides", "accepted"), [
    ({"cited_by_count": 100}, True),
    ({"cited_by_count": 1}, True),
    ({"cited_by_count": 0}, False),
    ({"cited_by_count": None}, False),
    ({"abstract_inverted_index": None, "cited_by_count": 500}, False),
    ({"abstract_inverted_index": {}}, False),
    ({"abstract_inverted_index": {"   ": [0]}}, False),
    ({"abstract_inverted_index": inverted("No abstract available.")}, False),
    ({"abstract_inverted_index": inverted("N/A")}, False),
    ({"abstract_inverted_index": inverted("Abstract unavailable")}, False),
])
def test_mandatory_criteria(overrides, accepted):
    result = run([make_work(1, **overrides)])
    assert kept(result) == (["W1"] if accepted else [])
    stats = result.session.stats
    assert stats.no_abstract + stats.no_citation == (0 if accepted else 1)


def test_abstract_and_title_are_cleaned_not_rejected():
    assert valid_abstract("<jats:p>Abstract Background: models with p < 0.05 &amp; more.</jats:p>") == (
        "Background: models with p < 0.05 & more.")
    assert clean_text("A <i>fast</i>  H<sub>2</sub>O   model") == "A fast H2O model"
    # « no abstract » au milieu d'un vrai résumé long n'est pas un texte générique
    long = "We study repositories where no abstract is deposited, " + "and measure the effect on retrieval. " * 6
    assert valid_abstract(long) is not None


def test_duplicate_is_kept_once_and_citations_are_not_summed():
    a = make_work(1, cited_by_count=40)
    b = make_work(2, doi=a["doi"], cited_by_count=12)
    result = run([a, b])
    assert kept(result) == ["W1"] and result.papers[0].cited_by_count == 40
    assert result.session.stats.duplicates == 1


def test_ranking_by_citations_then_most_recent():
    works = [make_work(1, cited_by_count=5), make_work(2, cited_by_count=900),
             make_work(3, cited_by_count=40, publication_date="2019-01-01", publication_year=2019),
             make_work(4, cited_by_count=40, publication_date="2024-01-01", publication_year=2024)]
    result = run(works)  # la source ne trie pas ici : le classement final est refait
    assert kept(result) == ["W2", "W4", "W3", "W1"]
    assert [p.rank for p in result.papers] == [1, 2, 3, 4]


def test_request_filters_and_sorts_at_the_source():
    seen = {}

    def handler(req):
        seen.update(req.url.params)
        return httpx.Response(200, json=page([]))

    with client_for(handler) as c:
        result = collect(FILTERS.model_copy(update={"max_results": 7}), c)
    assert "has_abstract:true" in seen["filter"] and "cited_by_count:>0" in seen["filter"]
    assert seen["sort"] == "cited_by_count:desc,publication_date:desc" and seen["per_page"] == "100"
    assert result.session.rules_version == 2 and result.session.stats.stop_reason == "exhausted"


def _pages(n_pages, per_page=10):
    """Une page sur deux est valide : il faut paginer pour atteindre l'objectif."""
    def handler(req):
        cursor = req.url.params["cursor"]
        i = 0 if cursor == "*" else int(cursor)
        works = [make_work(i * per_page + k, cited_by_count=1000 - (i * per_page + k) if k % 2 == 0 else 0)
                 for k in range(per_page)]
        return httpx.Response(200, json=page(works, next_cursor=str(i + 1) if i + 1 < n_pages else None))
    return handler


def test_pagination_continues_until_enough_valid_articles():
    progress = []
    with client_for(_pages(10)) as c:
        result = collect(FILTERS.model_copy(update={"max_results": 12}), c, on_progress=progress.append)
    stats = result.session.stats
    assert len(result.papers) == 12 and stats.pages_fetched == 3 and stats.stop_reason == "target_reached"
    assert result.session.errors == []
    cites = [p.cited_by_count for p in result.papers]
    assert cites == sorted(cites, reverse=True)
    assert [p["valid"] for p in progress] == [0, 5, 10, 12, 12]
    last = progress[-1]
    assert (last["state"], last["percent"], last["remaining"], last["examined"], last["no_citation"]) == (
        "done", 100, 0, 30, 15)


def test_shortfall_reports_real_number_and_reason():
    with client_for(_pages(2)) as c:
        result = collect(FILTERS, c)
    assert len(result.papers) == 10 and result.session.status == "completed"
    assert result.session.stats.stop_reason == "exhausted"
    assert "10 article(s) valides sur 100 demandés" in result.session.errors[-1]


def test_passing_mention_is_off_topic():
    terms = required_terms('"explainable AI" NOT "vision"')
    assert terms == [" explainable ai "]
    filler = "We forecast crop yields with satellite images. " * 20
    body = filler + "Explainable AI could help later."
    assert mentioned_only_in_passing("Crop yield forecasting", body, terms)
    assert not mentioned_only_in_passing("Explainable Artificial Intelligence: a survey", body, terms)  # titre
    assert not mentioned_only_in_passing("Crop yields", body, terms, ["crop yield"])  # mot-clé dans le titre
    assert not mentioned_only_in_passing("Crop yields", body + " We use explainable AI.", terms)  # deux fois
    assert not mentioned_only_in_passing("Crop yields", "Explainable AI is used. " + filler, terms)  # début
    assert not mentioned_only_in_passing("Crop yields", "Interpretable models only.", terms)  # variante : gardé
    # Sigle introduit puis réutilisé : ce n'est pas une mention en passant.
    acronym = filler + "Explainable artificial intelligence (XAI) is applied; XAI ranks the inputs."
    assert not mentioned_only_in_passing("Crop yields", acronym, terms)
    result = run([make_work(1, title="Crop yield forecasting", abstract_inverted_index=inverted(body))])
    assert kept(result) == [] and result.session.stats.off_topic == 1


def settings(data):
    return Settings(sciforecast_data_dir=data, _env_file=None)


def test_progress_file_route_and_old_sessions(tmp_path):
    old = tmp_path / "corpus" / "20260101T000000Z-aaaaaa"
    old.mkdir(parents=True)
    (old / "session.json").write_text(json.dumps({
        "id": old.name, "status": "completed", "started_at": "2026-01-01T00:00:00Z",
        "filters": {"query": "xai", "year_start": 2020, "year_end": 2021, "access": "all"},
        "stats": {"retained": 1}}), encoding="utf-8")
    (old / "papers.json").write_text(json.dumps([{"openalex_id": "W7", "rank": 1, "title": "Old paper",
                                                  "access_status": "metadata_only", "cited_by_count": 0,
                                                  "publication_year": 2020}]), encoding="utf-8")
    sid = "20261227T000000Z-bbbbbb"
    make = lambda: client_for(lambda req: httpx.Response(200, json=page([make_work(1)])))
    status, errors = run_collection(FILTERS, sid, 0.05, tmp_path, make, None, lambda: False)
    assert status == "completed" and "1 article(s) valides sur 100" in errors[0]
    c = TestClient(create_app(settings(tmp_path)))
    assert c.get(f"/research-sessions/{sid}/progress").json()["state"] == "done"
    assert c.get(f"/research-sessions/{old.name}/progress").json() == {}
    assert c.get("/research-sessions/..%2Fx/progress").status_code in (404, 422)
    assert c.get(f"/sessions/{old.name}/papers").json()["items"][0]["openalex_id"] == "W7"
    assert {s["id"] for s in c.get("/research-sessions").json()} == {old.name, sid}


@pytest.mark.parametrize(("session", "abstract_only"), [
    ({"rules_version": 2, "filters": {}}, True),
    ({"filters": {"content": "abstract"}}, True),
    ({"filters": {"access": "all"}}, True),  # ancienne session aussi
])
def test_ingestion_mode_follows_session_rules(tmp_path, monkeypatch, session, abstract_only):
    from sciforecast import cli

    seen = {}

    def fake_ingest(papers, *a, abstract_only=False, **kw):
        seen["abstract_only"] = abstract_only
        return {}

    monkeypatch.setattr("sciforecast.documents.ingest.ingest_session", fake_ingest)
    monkeypatch.setattr(cli, "_open_index", lambda s: type("I", (), {"count": lambda self: 0})())
    corpus = tmp_path / "corpus" / "S"
    corpus.mkdir(parents=True)
    (corpus / "papers.json").write_text("[]", encoding="utf-8")
    (corpus / "session.json").write_text(json.dumps(session), encoding="utf-8")
    assert cli.run_ingest(settings(tmp_path), "S") == 0
    assert seen["abstract_only"] is abstract_only
