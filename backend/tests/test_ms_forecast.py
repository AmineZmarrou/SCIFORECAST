"""forecast-service : appelé par l'orchestrateur pour l'étape « Tendances » (en mémoire, via ASGI)."""

import json
import threading

import httpx
from fastapi.testclient import TestClient
from pydantic import SecretStr

from conftest import authenticated_app as create_app
from sciforecast.config import Settings
from sciforecast.services import forecast as forecast_service
from test_j6_session_trends import SESSION, SID, mock_client


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")


def settings(data, **kw):
    return Settings(sciforecast_data_dir=data, openalex_api_key=SecretStr("k"), _env_file=None,
                    SCIFORECAST_INTERNAL_TOKEN="interne", **kw)


def test_service_computes_profile_and_runs_steps(tmp_path):
    write(tmp_path / "corpus" / SID / "session.json", SESSION)
    calls = []

    def run(argv):
        calls.append(argv)
        return 0, "ok"
    c = TestClient(forecast_service.create_app(settings(tmp_path), client_factory=mock_client, step_runner=run))
    assert c.post(f"/trends/{SID}").status_code == 401
    r = c.post(f"/trends/{SID}", headers={"X-Internal-Token": "interne"})
    assert r.status_code == 200 and r.json()["code"] == 0
    assert [a[0] for a in calls] == ["trends", "keywords"]
    assert (tmp_path / "trends" / SID / "profile.json").exists()
    assert c.post("/trends/bad", headers={"X-Internal-Token": "interne"}).status_code == 422
    assert c.post("/trends/20200101T000000Z-aaaaaa", headers={"X-Internal-Token": "interne"}).status_code == 404


def test_orchestrator_delegates_trends_step(tmp_path):
    write(tmp_path / "corpus" / SID / "session.json", SESSION)
    seen = {}

    def run(argv):
        seen.setdefault("threads", set()).add(threading.current_thread().name)
        return 0, ""
    svc = forecast_service.create_app(settings(tmp_path), client_factory=mock_client, step_runner=run)
    orch_calls = []
    orch = create_app(settings(tmp_path, SCIFORECAST_FORECAST_URL="http://forecast:8091"), wait_jobs=True,
                      step_runner=lambda a: orch_calls.append(a) or (0, ""),
                      service_transport=httpx.ASGITransport(app=svc))
    job = TestClient(orch).post(f"/sessions/{SID}/pipeline", json={"steps": ["trends"]}).json()
    assert job["status"] == "completed", job
    assert orch_calls == []                      # l'orchestrateur n'a rien calculé lui-même
    assert (tmp_path / "trends" / SID / "profile.json").exists()


def test_service_failure_and_unavailability_are_reported(tmp_path):
    write(tmp_path / "corpus" / SID / "session.json", SESSION)
    svc = forecast_service.create_app(settings(tmp_path), client_factory=mock_client,
                                      step_runner=lambda a: (1, "HTTP 429 rate limit"))
    orch = create_app(settings(tmp_path, SCIFORECAST_FORECAST_URL="http://forecast:8091"), wait_jobs=True,
                      service_transport=httpx.ASGITransport(app=svc))
    job = TestClient(orch).post(f"/sessions/{SID}/pipeline", json={"steps": ["trends"]}).json()
    assert job["status"] == "failed" and "quota" in job["errors"][0]

    def down(req):
        raise httpx.ConnectError("refusé")
    orch = create_app(settings(tmp_path, SCIFORECAST_FORECAST_URL="http://forecast:8091"), wait_jobs=True,
                      service_transport=httpx.MockTransport(down))
    job = TestClient(orch).post(f"/sessions/{SID}/pipeline", json={"steps": ["trends"]}).json()
    assert job["status"] == "failed" and "indisponible" in job["errors"][0]
