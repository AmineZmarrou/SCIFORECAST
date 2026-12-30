import json
from datetime import datetime, timezone

import httpx
import pytest

from conftest import make_work
from sciforecast.collect import collect
from sciforecast.connectors.openalex import OpenAlexClient, OpenAlexError, classify_access, parse_work, reconstruct_abstract
from sciforecast.export import export_corpus
from sciforecast.models import AccessStatus, SearchFilters

NOW = datetime(2026, 1, 1, tzinfo=timezone.utc)
FILTERS = SearchFilters(query='"explainable AI"', year_start=2017, year_end=2025, max_results=100)


def page(results, next_cursor=None, count=None, cost=0.001):
    return {"meta": {"count": count if count is not None else len(results), "next_cursor": next_cursor,
                     "cost_usd": cost}, "results": results}


def client_for(handler, **kw):
    return OpenAlexClient(transport=httpx.MockTransport(handler), sleep=lambda s: None, **kw)


# --- parsing / accès (F03, F04) ---------------------------------------------

def test_reconstruct_abstract_orders_words():
    assert reconstruct_abstract({"world": [1], "hello": [0], "again": [2]}) == "hello world again"
    assert reconstruct_abstract(None) is None


def test_access_full_text_when_oa_location():
    w = make_work(1, open_access={"is_oa": True, "oa_status": "gold", "oa_url": "https://x"},
                  best_oa_location={"pdf_url": "https://x.pdf", "license": "cc-by"})
    assert classify_access(w, "abstract") is AccessStatus.FULL_TEXT


def test_access_abstract_only_is_not_full_text():
    w = make_work(1)
    assert classify_access(w, "some abstract") is AccessStatus.ABSTRACT_ONLY


def test_access_metadata_only():
    w = make_work(1, abstract_inverted_index=None)
    assert classify_access(w, None) is AccessStatus.METADATA_ONLY


def test_parse_work_keeps_provenance():
    w = make_work(7, is_retracted=True,
                  open_access={"is_oa": True, "oa_status": "green", "oa_url": "https://repo/x"},
                  best_oa_location={"pdf_url": "https://repo/x.pdf", "license": "cc-by", "version": "acceptedVersion",
                                    "landing_page_url": "https://repo/x"})
    p = parse_work(w, rank=3, retrieved_at=NOW)
    assert p.openalex_id == "W7"
    assert p.doi == "10.1000/xai.7"
    assert p.license == "cc-by" and p.version == "acceptedVersion"
    assert p.is_retracted is True
    assert p.landing_page_url == "https://doi.org/10.1000/xai.7"
    assert p.source_ids["openalex"].endswith("W7")
    assert p.abstract == "We explain models"
    assert p.rank == 3


def test_all_open_pdf_locations_collected():
    w = make_work(1, best_oa_location={"pdf_url": "https://a/x.pdf"}, locations=[
        {"is_oa": True, "pdf_url": "https://a/x.pdf"},
        {"is_oa": True, "pdf_url": "https://repo/y.pdf"},
        {"is_oa": False, "pdf_url": "https://paywall/z.pdf"},
    ])
    p = parse_work(w, rank=1, retrieved_at=NOW)
    assert p.oa_pdf_urls == ["https://a/x.pdf", "https://repo/y.pdf"]


def test_arxiv_doi_flagged_as_preprint():
    p = parse_work(make_work(1, doi="https://doi.org/10.48550/arXiv.2101.00001"), rank=1, retrieved_at=NOW)
    assert p.is_preprint is True


# --- client HTTP (F05) --------------------------------------------------------

def test_cursor_pagination_and_cost():
    calls = []

    def handler(req: httpx.Request):
        cursor = req.url.params["cursor"]
        calls.append(cursor)
        if cursor == "*":
            return httpx.Response(200, json=page([make_work(i) for i in range(3)], next_cursor="c2", count=5))
        return httpx.Response(200, json=page([make_work(i) for i in range(3, 5)], next_cursor=None, count=5))

    with client_for(handler) as c:
        result = collect(FILTERS, c)
    assert calls == ["*", "c2"]
    assert result.session.stats.retained == 5
    assert result.session.status == "completed"
    assert result.session.cost_usd == pytest.approx(0.002)


def test_stops_at_max_results():
    def handler(req):
        return httpx.Response(200, json=page([make_work(i) for i in range(5)], next_cursor="more"))

    f = FILTERS.model_copy(update={"max_results": 3})
    with client_for(handler) as c:
        result = collect(f, c)
    assert len(result.papers) == 3
    assert result.session.stats.pages_fetched == 1


def test_retry_on_429_then_success():
    attempts = {"n": 0}

    def handler(req):
        attempts["n"] += 1
        if attempts["n"] < 3:
            return httpx.Response(429, headers={"Retry-After": "1"})
        return httpx.Response(200, json=page([make_work(1)]))

    with client_for(handler, max_retries=4) as c:
        result = collect(FILTERS, c)
    assert attempts["n"] == 3
    assert result.session.status == "completed"


def test_retries_are_bounded_and_partial_result_flagged():
    def handler(req):
        if req.url.params["cursor"] == "*":
            return httpx.Response(200, json=page([make_work(1), make_work(2)], next_cursor="c2"))
        return httpx.Response(503)

    with client_for(handler, max_retries=2) as c:
        result = collect(FILTERS, c)
    s = result.session
    assert s.partial is True and s.status == "partial"
    assert len(result.papers) == 2
    assert "3 tentatives" in s.errors[0]


def test_timeout_without_any_result_fails():
    def handler(req):
        raise httpx.ReadTimeout("timeout", request=req)

    with client_for(handler, max_retries=1) as c:
        result = collect(FILTERS, c)
    assert result.session.status == "failed"
    assert result.papers == []


def test_client_error_not_retried():
    attempts = {"n": 0}

    def handler(req):
        attempts["n"] += 1
        return httpx.Response(400, text="invalid filter")

    with client_for(handler, max_retries=4) as c, pytest.raises(OpenAlexError):
        c.fetch_page("bad", "*", 10)
    assert attempts["n"] == 1


def test_empty_response():
    with client_for(lambda req: httpx.Response(200, json=page([]))) as c:
        result = collect(FILTERS, c)
    assert result.session.status == "completed"
    assert result.papers == []


def test_api_key_sent_but_not_cached(tmp_path):
    seen = {}

    def handler(req):
        seen.update(req.url.params)
        return httpx.Response(200, json=page([make_work(1)]))

    with client_for(handler, api_key="SECRET123", cache_dir=tmp_path) as c:
        c.fetch_page("f", "*", 10)
    assert seen["api_key"] == "SECRET123"
    for f in tmp_path.iterdir():
        assert "SECRET123" not in f.read_text(encoding="utf-8")


def test_cache_avoids_second_request(tmp_path):
    calls = {"n": 0}

    def handler(req):
        calls["n"] += 1
        return httpx.Response(200, json=page([make_work(1)]))

    with client_for(handler, cache_dir=tmp_path) as c:
        first = c.fetch_page("f", "*", 10)
        second = c.fetch_page("f", "*", 10)
    assert calls["n"] == 1
    assert not first.from_cache and second.from_cache and second.cost_usd == 0


# --- travaux rétractés ou retirés (F04) ---------------------------------------

def test_include_pulled_is_requested():
    seen = {}

    def handler(req):
        seen.update(req.url.params)
        return httpx.Response(200, json=page([]))

    with client_for(handler) as c:
        result = collect(FILTERS, c)
    assert seen["include_pulled"] == "true"
    assert result.session.request_params == {"include_pulled": "true",
                                             "sort": "cited_by_count:desc,publication_date:desc"}


def test_pulled_work_excluded_but_traced():
    pulled = make_work(1, is_retracted=True, is_pulled=True, pull_notice_works=[
        {"id": "https://openalex.org/W999", "link_type": "retraction"}])
    replaced = make_work(2, is_retracted=True, is_pulled=False)  # retract-and-replace : la version corrigée reste
    with client_for(lambda req: httpx.Response(200, json=page([pulled, replaced, make_work(3)]))) as c:
        result = collect(FILTERS, c)
    assert [p.openalex_id for p in result.papers] == ["W2", "W3"]
    assert result.papers[0].is_retracted is True
    assert len(result.exclusions) == 1
    assert result.exclusions[0].openalex_id == "W1"
    assert "retraction:W999" in result.exclusions[0].reason


# --- contrôle strict des filtres et critère T01 -------------------------------

def test_out_of_range_years_excluded_client_side():
    works = [make_work(1, publication_year=2016), make_work(2, publication_year=2026), make_work(3)]
    with client_for(lambda req: httpx.Response(200, json=page(works))) as c:
        result = collect(FILTERS, c)
    assert [p.openalex_id for p in result.papers] == ["W3"]
    assert len(result.exclusions) == 2


def test_t01_acceptance_on_mixed_corpus(tmp_path):
    """T01 : dates dans la plage, aucun doublon DOI, statut d'accès pour chaque article."""
    works = [make_work(i, publication_year=2015 + (i % 12)) for i in range(40)]
    works += [make_work(100 + i, doi=f"https://doi.org/10.1000/XAI.{i}") for i in range(10)]  # doublons DOI
    works.append(make_work(200, abstract_inverted_index=None))
    works.append(make_work(201, open_access={"is_oa": True, "oa_status": "gold", "oa_url": "https://oa"},
                           best_oa_location={"landing_page_url": "https://oa"}))

    with client_for(lambda req: httpx.Response(200, json=page(works))) as c:
        result = collect(FILTERS, c)

    assert result.papers, "le corpus de test ne doit pas être vide"
    assert all(2017 <= p.publication_year <= 2025 for p in result.papers)
    dois = [p.doi for p in result.papers if p.doi]
    assert len(dois) == len(set(dois))
    assert all(p.access_status in AccessStatus for p in result.papers)
    assert set(result.session.stats.by_access_status) == {"abstract_only", "full_text"}
    assert "W200" not in {p.openalex_id for p in result.papers}  # sans résumé : écarté

    out = export_corpus(result, tmp_path)
    session = json.loads((out / "session.json").read_text(encoding="utf-8"))
    assert session["request_filter"] and session["started_at"]
    assert (out / "papers.csv").exists()
    assert len(json.loads((out / "papers.json").read_text(encoding="utf-8"))) == len(result.papers)
