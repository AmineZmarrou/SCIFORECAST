"""collection-service : collecte confiée par l'orchestrateur, annulation transmise par l'état partagé."""

import threading

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from conftest import make_work
from conftest import authenticated_app as create_app
from sciforecast.api.jobs import JobRunner
from sciforecast.config import Settings
from sciforecast.connectors.openalex import OpenAlexClient
from sciforecast.services import collection as collection_service

BODY = {"filters": {"query": '"explainable AI"', "year_start": 2017, "year_end": 2025, "max_results": 10}}


def page(results, next_cursor=None):
    return {"meta": {"count": 999, "next_cursor": next_cursor, "cost_usd": 0.001}, "results": results}


def settings(data, **kw):
    return Settings(sciforecast_data_dir=data, openalex_api_key=SecretStr("k"), _env_file=None,
                    SCIFORECAST_INTERNAL_TOKEN="interne", **kw)


def mock(handler):
    return lambda: OpenAlexClient(transport=httpx.MockTransport(handler), sleep=lambda s: None)


def wait_done(c, job_id):
    for _ in range(200):
        j = c.get(f"/jobs/{job_id}").json()
        if j["finished_at"]:
            return j
        threading.Event().wait(0.05)
    raise AssertionError("traitement non terminé")


def test_service_requires_token_and_validates(tmp_path):
    c = TestClient(collection_service.create_app(settings(tmp_path), client_factory=mock(
        lambda r: httpx.Response(200, json=page([make_work(1)])))))
    body = {**BODY, "session_id": "20261212T000000Z-abcdef", "max_cost_usd": 0.01}
    assert c.post("/collect", json=body).status_code == 401
    h = {"X-Internal-Token": "interne"}
    assert c.post("/collect", json={**body, "session_id": "../x"}, headers=h).status_code == 422
    assert c.post("/collect", json={**body, "max_cost_usd": 9}, headers=h).status_code == 422
    r = c.post("/collect", json=body, headers=h)
    assert r.status_code == 200 and r.json()["status"] == "completed"
    assert (tmp_path / "corpus" / body["session_id"] / "papers.json").exists()


def test_orchestrator_delegates_collection(tmp_path):
    def handler(req):
        return httpx.Response(200, json=page([make_work(1), make_work(2), make_work(3, publication_year=2010)]))
    svc = collection_service.create_app(settings(tmp_path), client_factory=mock(handler))
    orch = create_app(settings(tmp_path, SCIFORECAST_COLLECTION_URL="http://collection:8092"), wait_jobs=True,
                      client_factory=mock(lambda r: pytest.fail("l'orchestrateur ne doit pas appeler OpenAlex")),
                      service_transport=httpx.ASGITransport(app=svc))
    c = TestClient(orch)
    job = c.post("/research-sessions", json=BODY).json()
    assert job["status"] == "completed", job
    assert c.get(f"/sessions/{job['session_id']}/papers").json()["total"] == 2


def test_cancel_reaches_the_service_through_shared_state(tmp_path):
    gate = threading.Event()

    def handler(req):
        gate.wait(5)
        return httpx.Response(200, json=page([make_work(int(req.url.params["cursor"].strip("c*") or 0) * 10 + i)
                                              for i in range(5)], next_cursor="c1"))
    runner = JobRunner(tmp_path / "jobs")
    svc = collection_service.create_app(settings(tmp_path), client_factory=mock(handler),
                                        cancel_reader=lambda jid: runner.get(jid).cancel_requested)
    orch = create_app(settings(tmp_path, SCIFORECAST_COLLECTION_URL="http://collection:8092"), job_runner=runner,
                      service_transport=httpx.ASGITransport(app=svc))
    c = TestClient(orch)
    body = {"filters": {**BODY["filters"], "max_results": 200}}
    job = c.post("/research-sessions", json=body).json()
    assert c.post(f"/jobs/{job['id']}/cancel").json()["cancel_requested"] is True
    gate.set()
    j = wait_done(c, job["id"])
    assert j["status"] == "cancelled" and any("annulation" in e for e in j["errors"])


def test_unavailable_service_fails_the_job(tmp_path):
    def down(req):
        raise httpx.ConnectError("refusé")
    orch = create_app(settings(tmp_path, SCIFORECAST_COLLECTION_URL="http://collection:8092"), wait_jobs=True,
                      service_transport=httpx.MockTransport(down))
    job = TestClient(orch).post("/research-sessions", json=BODY).json()
    assert job["status"] == "failed" and "indisponible" in job["errors"][0]
