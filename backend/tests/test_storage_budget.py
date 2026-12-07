import httpx
import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from conftest import make_work
from sciforecast.collect import collect
from sciforecast.connectors.openalex import OpenAlexClient
from sciforecast.models import SearchFilters
from sciforecast.storage.db import (
    JobRow, PaperRow, ResearchSessionRow, SessionPaperRow, init_db, make_engine, save_collection, session_paper_ids,
)

FILTERS = SearchFilters(query='"explainable AI"', year_start=2017, year_end=2025, max_results=100)


def page(results, next_cursor=None, cost=0.001):
    return {"meta": {"count": 1000, "next_cursor": next_cursor, "cost_usd": cost}, "results": results}


def client_for(handler):
    return OpenAlexClient(transport=httpx.MockTransport(handler), sleep=lambda s: None)


def endless_pages(req: httpx.Request) -> httpx.Response:
    n = int(req.url.params["cursor"].lstrip("c") or 0) if req.url.params["cursor"] != "*" else 0
    works = [make_work(n * 10 + i) for i in range(10)]
    return httpx.Response(200, json=page(works, next_cursor=f"c{n + 1}", cost=0.01))


# --- budget (NF05) ------------------------------------------------------------

def test_budget_stops_collection_and_flags_partial():
    with client_for(endless_pages) as c:
        result = collect(FILTERS, c, max_cost_usd=0.03)
    s = result.session
    assert s.stats.pages_fetched == 3
    assert s.cost_usd == pytest.approx(0.03)
    assert s.partial and s.status == "partial"
    assert "budget atteint" in s.errors[0]
    assert len(result.papers) == 30


def test_budget_not_flagged_when_last_page_reached():
    def handler(req):
        return httpx.Response(200, json=page([make_work(1)], next_cursor=None, cost=0.05))

    with client_for(handler) as c:
        result = collect(FILTERS, c, max_cost_usd=0.01)
    assert result.session.status == "completed"


def test_no_budget_means_no_limit():
    f = FILTERS.model_copy(update={"max_results": 50})
    with client_for(endless_pages) as c:
        result = collect(f, c, max_cost_usd=None)
    assert result.session.status == "completed"
    assert len(result.papers) == 50


# --- stockage -----------------------------------------------------------------

@pytest.fixture
def engine():
    eng = make_engine("sqlite://")
    init_db(eng)
    return eng


def _run(works):
    with client_for(lambda req: httpx.Response(200, json=page(works))) as c:
        return collect(FILTERS, c)


def test_save_collection_persists_session_papers_and_job(engine):
    works = [make_work(i) for i in range(5)] + [make_work(99, publication_year=2010)]
    result = _run(works)
    job_id = save_collection(engine, result)

    with Session(engine) as db:
        row = db.get(ResearchSessionRow, result.session.id)
        assert row.status == "completed"
        assert row.request_filter == result.session.request_filter
        assert row.filters["year_start"] == 2017
        assert len(row.exclusions) == 1
        assert db.scalar(select(func.count()).select_from(PaperRow)) == 5
        job = db.get(JobRow, job_id)
        assert job.kind == "collect" and job.status == "completed"
        statuses = set(db.scalars(select(SessionPaperRow.access_status)))
        assert statuses == {"abstract_only"}

    assert session_paper_ids(engine, result.session.id) == [f"W{i}" for i in range(5)]


def test_paper_shared_between_sessions_is_updated_not_duplicated(engine):
    save_collection(engine, _run([make_work(1, cited_by_count=10)]))
    second = _run([make_work(1, cited_by_count=25)])
    save_collection(engine, second)

    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(PaperRow)) == 1
        assert db.get(PaperRow, "W1").cited_by_count == 25
        assert db.scalar(select(func.count()).select_from(ResearchSessionRow)) == 2
        assert db.scalar(select(func.count()).select_from(SessionPaperRow)) == 2


def test_failed_save_leaves_no_partial_rows(engine):
    result = _run([make_work(1)])
    save_collection(engine, result)
    with pytest.raises(Exception):
        save_collection(engine, result)  # même identifiant de session : violation de clé primaire
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(ResearchSessionRow)) == 1
        assert db.scalar(select(func.count()).select_from(JobRow)) == 1
