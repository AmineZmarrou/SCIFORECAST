"""Microservices : disjoncteur, report-service, et orchestrateur qui l'appelle (en mémoire, via ASGI)."""

import asyncio
import json

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from conftest import authenticated_app as create_app
from sciforecast.config import Settings
from sciforecast.services import report as report_service
from sciforecast.services.common import CircuitBreaker, ServiceClient, ServiceUnavailable

SID = "20261207T192859Z-f44a6e"


# --- disjoncteur --------------------------------------------------------------

class Clock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


def run(coro):
    return asyncio.run(coro)


def client_with(handler, breaker):
    return ServiceClient("x", "http://x", None, transport=httpx.MockTransport(handler), breaker=breaker)


def test_breaker_opens_after_failures_then_recovers():
    clock = Clock()
    br = CircuitBreaker("x", fail_max=2, reset_s=10, clock=clock)
    calls = {"n": 0, "ok": False}

    def handler(req):
        calls["n"] += 1
        return httpx.Response(200 if calls["ok"] else 503)

    async def scenario():
        c = client_with(handler, br)
        for _ in range(2):
            with pytest.raises(ServiceUnavailable):
                await c.get("/")
        assert br.state == "open"
        with pytest.raises(ServiceUnavailable, match="disjoncteur ouvert"):
            await c.get("/")
        assert calls["n"] == 2                       # ouvert : aucun appel réseau
        clock.t = 11
        assert br.state == "half-open"
        calls["ok"] = True
        assert (await c.get("/")).status_code == 200  # essai réussi : fermé
        assert br.state == "closed" and br.failures == 0
        await c.aclose()
    run(scenario())


def test_breaker_reopens_when_trial_fails_and_ignores_4xx():
    clock = Clock()
    br = CircuitBreaker("x", fail_max=1, reset_s=5, clock=clock)

    async def scenario():
        c = client_with(lambda r: httpx.Response(500), br)
        with pytest.raises(ServiceUnavailable):
            await c.get("/")
        clock.t = 6
        with pytest.raises(ServiceUnavailable):
            await c.get("/")                          # essai en échec
        assert br.state == "open"
        c4 = client_with(lambda r: httpx.Response(404), CircuitBreaker("y", fail_max=1))
        assert (await c4.get("/")).status_code == 404 and c4.breaker.state == "closed"
        down = client_with(lambda r: (_ for _ in ()).throw(httpx.ConnectError("refusé")), CircuitBreaker("z", fail_max=1))
        with pytest.raises(ServiceUnavailable, match="ConnectError"):
            await down.get("/")
        assert down.breaker.state == "open"
        for x in (c, c4, down):
            await x.aclose()
    run(scenario())


# --- report-service ----------------------------------------------------------------

def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")


@pytest.fixture
def data(tmp_path):
    write(tmp_path / "corpus" / SID / "session.json", {
        "id": SID, "source": "openalex", "request_filter": "f", "started_at": "x", "status": "completed", "errors": [],
        "filters": {"query": "q", "year_start": 2017, "year_end": 2025}, "stats": {"retained": 0}})
    write(tmp_path / "corpus" / SID / "papers.json", [])
    return tmp_path


def settings(data, **kw):
    return Settings(sciforecast_data_dir=data, openalex_api_key=SecretStr("k"), _env_file=None,
                    SCIFORECAST_INTERNAL_TOKEN="interne", **kw)


def test_report_service_requires_internal_token_and_validates(data):
    c = TestClient(report_service.create_app(settings(data)))
    assert c.get("/health").json()["service"] == "report"
    assert c.get(f"/reports/{SID}.pdf", params={"fiches_version": "fiche-v5"}).status_code == 401
    h = {"X-Internal-Token": "interne"}
    r = c.get(f"/reports/{SID}.pdf", params={"fiches_version": "fiche-v5"}, headers=h)
    assert r.status_code == 200 and r.content.startswith(b"%PDF")
    assert c.get("/reports/../x.pdf", params={"fiches_version": "fiche-v5"}, headers=h).status_code in (404, 422)
    assert c.get(f"/reports/{SID}.pdf", params={"fiches_version": "../etc"}, headers=h).status_code == 422
    assert c.get("/reports/20200101T000000Z-aaaaaa.pdf", params={"fiches_version": "fiche-v5"},
                 headers=h).status_code == 404


def test_orchestrator_delegates_pdf_to_report_service(data):
    svc = report_service.create_app(settings(data))
    orch = create_app(settings(data, SCIFORECAST_REPORT_URL="http://report:8090"),
                      service_transport=httpx.ASGITransport(app=svc))
    with TestClient(orch) as c:
        r = c.get(f"/sessions/{SID}/report.pdf")
        assert r.status_code == 200 and r.content.startswith(b"%PDF")
        assert f"rapport-{SID}.pdf" in r.headers["content-disposition"]


def test_orchestrator_returns_503_when_report_service_is_down(data):
    def down(req):
        raise httpx.ConnectError("refusé")
    orch = create_app(settings(data, SCIFORECAST_REPORT_URL="http://report:8090"),
                      service_transport=httpx.MockTransport(down))
    with TestClient(orch) as c:
        for _ in range(3):
            assert c.get(f"/sessions/{SID}/report.pdf").status_code == 503
        r = c.get(f"/sessions/{SID}/report.pdf")
        assert r.status_code == 503 and "disjoncteur ouvert" in r.json()["detail"]
