"""J6 : API FastAPI (routes, validation, jeton, annulation, absence de fuite de secrets)."""

import json
import threading

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from conftest import make_work
from conftest import authenticated_app as create_app
from sciforecast.config import Settings
from sciforecast.connectors.openalex import OpenAlexClient

SID = "20261207T192859Z-f44a6e"


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")


@pytest.fixture
def data(tmp_path):
    c = tmp_path / "corpus" / SID
    write(c / "session.json", {"id": SID, "filters": {"query": '"explainable AI"'}, "status": "completed",
                               "source": "openalex", "request_filter": "f", "started_at": "2026-12-07T19:28:59Z",
                               "stats": {"retained": 2}, "errors": []})
    write(c / "papers.json", [
        {"openalex_id": "W1", "rank": 1, "title": "A", "access_status": "full_text", "publication_year": 2021},
        {"openalex_id": "W22", "rank": 2, "title": "B", "access_status": "abstract_only", "publication_year": 2020,
         "abstract": "We study graph models.", "authors": ["Ada Lovelace"], "venue": "J", "cited_by_count": 7}])
    write(tmp_path / "fiches" / SID / "fiche-v5" / "W1.json", {"paper_id": "W1", "content": {"results": []}})
    write(tmp_path / "synthesis" / SID / "synthesis.json", {"themes": [], "version": "synthesis-v2"})
    write(tmp_path / "trends" / "trends.json", {
        "series": {"query": '"explainable AI"', "points": [], "notes": []}, "chosen_model": "drift",
        "chosen_reason": "r", "scores": [], "forecast": [], "baseline_forecast": []})
    return tmp_path


def settings_for(data_dir, token=None, api_key="SECRET-OPENALEX-KEY"):
    return Settings(sciforecast_data_dir=data_dir, SCIFORECAST_API_TOKEN=token, openalex_api_key=SecretStr(api_key),
                    _env_file=None)


def mock_client(handler):
    return lambda: OpenAlexClient(transport=httpx.MockTransport(handler), sleep=lambda s: None)


def page(results, next_cursor=None):
    return {"meta": {"count": 999, "next_cursor": next_cursor, "cost_usd": 0.001}, "results": results}


def api(data, token=None, handler=None, wait=True):
    return TestClient(create_app(settings_for(data, token), client_factory=mock_client(handler) if handler else None,
                                 wait_jobs=wait))


# --- lecture ------------------------------------------------------------------------

def test_health_and_read_routes(data):
    c = api(data)
    assert c.get("/health").json()["status"] == "ok"
    assert [s["id"] for s in c.get("/research-sessions").json()] == [SID]
    assert c.get(f"/research-sessions/{SID}").json()["session"]["status"] == "completed"
    p = c.get(f"/sessions/{SID}/papers", params={"access": "full_text"}).json()
    assert p["total"] == 1 and p["items"][0]["openalex_id"] == "W1"
    assert c.get("/papers/W1/analysis").json()["status"] == "disponible"
    without = c.get("/papers/W22/analysis").json()
    assert without["fiche"] is None
    # Avant tout traitement, la page de l'article montre déjà son résumé.
    assert without["paper"]["abstract"] == "We study graph models." and without["paper"]["cited_by_count"] == 7
    assert without["paper"]["authors"] == ["Ada Lovelace"] and c.get("/papers/W1/analysis").json()["paper"]["abstract"] is None
    assert c.get(f"/sessions/{SID}/synthesis").json()["synthesis"]["version"] == "synthesis-v2"
    f = c.get(f"/sessions/{SID}/forecasts").json()
    assert f["same_query"] is True and f["chosen_model"] == "drift"
    r = c.get(f"/sessions/{SID}/report").json()
    assert len(r["bibliography"]) == 2 and r["synthesis"]["version"] == "synthesis-v2"


def test_papers_sort_and_filters(data):
    write(data / "corpus" / SID / "papers.json", [
        {"openalex_id": "W1", "rank": 1, "title": "Alpha GNN", "access_status": "full_text", "publication_year": 2021,
         "cited_by_count": 5},
        {"openalex_id": "W22", "rank": 2, "title": "Beta", "access_status": "abstract_only", "publication_year": 2019,
         "cited_by_count": 50},
        {"openalex_id": "W3", "rank": 3, "title": "Gamma GNN", "access_status": "full_text", "publication_year": 2024,
         "cited_by_count": 1}])
    c = api(data)
    ids = lambda **p: [x["openalex_id"] for x in c.get(f"/sessions/{SID}/papers", params=p).json()["items"]]  # noqa: E731
    assert ids() == ["W1", "W22", "W3"]                                   # pertinence
    assert ids(sort="citations") == ["W22", "W1", "W3"]                   # plus cité d'abord
    assert ids(sort="year") == ["W3", "W1", "W22"] and ids(sort="year", order="asc") == ["W22", "W1", "W3"]
    assert ids(year_min=2020, year_max=2022) == ["W1"]
    assert ids(has_fiche="true") == ["W1"] and ids(has_fiche="false") == ["W22", "W3"]
    assert ids(q="gnn", sort="citations") == ["W1", "W3"]
    r = c.get(f"/sessions/{SID}/papers").json()
    assert r["years"] == [2019, 2024] and r["with_fiche"] == 1 and r["items"][0]["has_fiche"] is True
    assert c.get(f"/sessions/{SID}/papers", params={"sort": "titre"}).status_code == 422


def test_analysis_prefers_session_with_a_fiche(data):
    newer = "20261208T000000Z-aaaaaa"
    write(data / "corpus" / newer / "session.json", {"id": newer, "filters": {"query": "q"}, "status": "completed",
                                                     "started_at": "2026-12-08", "stats": {"retained": 1}})
    write(data / "corpus" / newer / "papers.json", [{"openalex_id": "W1", "rank": 1, "title": "A",
                                                     "access_status": "full_text"}])
    c = api(data)
    a = c.get("/papers/W1/analysis").json()
    assert a["session_id"] == SID and a["status"] == "disponible"  # la session plus récente n'a pas de fiche
    b = c.get("/papers/W1/analysis", params={"session_id": newer}).json()
    assert b["session_id"] == newer and b["fiche"] is None


def test_missing_parts_are_404_or_flagged(data):
    (data / "synthesis" / SID / "synthesis.json").unlink()
    c = api(data)
    assert c.get(f"/sessions/{SID}/synthesis").status_code == 404
    assert c.get(f"/sessions/{SID}/report").json()["synthesis"]["available"] is False
    assert c.get("/papers/W999/analysis").status_code == 404
    assert c.get("/research-sessions/20990101T000000Z-abcdef").status_code == 404


@pytest.mark.parametrize("bad", ["..", "..%2F..%2F.env", "20261207T192859Z-F44A6E", "x" * 40])
def test_path_traversal_rejected(data, bad):
    c = api(data)
    assert c.get(f"/sessions/{bad}/papers").status_code in (404, 422)
    assert c.get(f"/papers/{bad}/analysis").status_code in (404, 422)


# --- sécurité ---------------------------------------------------------------------

def test_token_required_when_configured(data):
    c = api(data, token=SecretStr("t0ken"))
    assert c.get("/health").status_code == 200 and c.get("/health").json()["auth_required"] is True
    assert c.get("/research-sessions").status_code == 401
    assert c.get("/research-sessions", headers={"Authorization": "Bearer wrong"}).status_code == 401
    assert c.get("/research-sessions", headers={"Authorization": "Bearer t0ken"}).status_code == 200


def test_secrets_never_returned(data):
    def handler(req):
        return httpx.Response(200, json=page([make_work(1), make_work(2)]))

    c = api(data, handler=handler)
    job = c.post("/research-sessions", json={"filters": {"query": '"explainable AI"', "year_start": 2017,
                                                         "year_end": 2025, "max_results": 5}}).json()
    bodies = [c.get(u).text for u in ("/health", "/research-sessions", f"/research-sessions/{job['session_id']}",
                                      f"/jobs/{job['id']}", f"/sessions/{job['session_id']}/report")]
    assert all("SECRET-OPENALEX-KEY" not in b for b in bodies)


def test_refuses_public_bind_without_token(data, monkeypatch):
    from sciforecast.api.app import check_exposure

    monkeypatch.delenv("SCIFORECAST_API_HOST", raising=False)  # l'image Docker le fixe à 0.0.0.0

    with pytest.raises(SystemExit, match="sans SCIFORECAST_API_TOKEN"):
        check_exposure(Settings(sciforecast_data_dir=data, SCIFORECAST_API_HOST="0.0.0.0", _env_file=None))
    check_exposure(Settings(sciforecast_data_dir=data, SCIFORECAST_API_HOST="0.0.0.0",
                            SCIFORECAST_API_TOKEN="x", _env_file=None))
    check_exposure(Settings(sciforecast_data_dir=data, _env_file=None))  # 127.0.0.1 par défaut


def test_internal_error_hides_details(data):
    (data / "corpus" / SID / "papers.json").write_text("{not json", encoding="utf-8")
    c = TestClient(create_app(settings_for(data)), raise_server_exceptions=False)
    r = c.get(f"/sessions/{SID}/papers")
    assert r.status_code == 500 and r.json() == {"detail": "erreur interne"}


# --- traitements longs --------------------------------------------------------------

def test_create_session_runs_collection_and_exports(data):
    def handler(req):
        return httpx.Response(200, json=page([make_work(1), make_work(2), make_work(3, publication_year=2010)]))

    c = api(data, handler=handler)
    r = c.post("/research-sessions", json={"filters": {"query": '"explainable AI"', "year_start": 2017,
                                                       "year_end": 2025, "max_results": 10}})
    assert r.status_code == 202
    job = c.get(f"/jobs/{r.json()['id']}").json()
    assert job["status"] == "completed"
    papers = c.get(f"/sessions/{job['session_id']}/papers").json()
    assert papers["total"] == 2  # l'article de 2010 est exclu par le contrôle des filtres


@pytest.mark.parametrize("body", [
    {"filters": {"query": "a,b", "year_start": 2017, "year_end": 2025}},
    {"filters": {"query": "xai", "year_start": 2025, "year_end": 2017}},
    {"filters": {"query": "xai", "year_start": 2017, "year_end": 2025, "max_results": 1000}},
    {"filters": {"query": "xai", "year_start": 2017, "year_end": 2025}, "max_cost_usd": 5},
])
def test_invalid_requests_rejected(data, body):
    assert api(data).post("/research-sessions", json=body).status_code == 422


def test_cancel_and_single_job_at_a_time(data):
    gate = threading.Event()

    def handler(req):
        gate.wait(5)
        return httpx.Response(200, json=page([make_work(int(req.url.params["cursor"].strip("c*") or 0) * 10 + i)
                                              for i in range(5)], next_cursor="c1"))

    c = api(data, handler=handler, wait=False)
    body = {"filters": {"query": "xai", "year_start": 2017, "year_end": 2025, "max_results": 200}}
    job = c.post("/research-sessions", json=body).json()
    assert c.post("/research-sessions", json=body).status_code == 409  # un seul traitement à la fois
    assert c.post(f"/jobs/{job['id']}/cancel").json()["cancel_requested"] is True
    gate.set()
    for _ in range(100):
        j = c.get(f"/jobs/{job['id']}").json()
        if j["finished_at"]:
            break
        threading.Event().wait(0.05)
    assert j["status"] == "cancelled" and any("annulation" in e for e in j["errors"])
    assert c.post("/jobs/inconnu/cancel").status_code == 404
