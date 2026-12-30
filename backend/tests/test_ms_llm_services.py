"""analysis-service et synthesis-service : étapes confiées par l'orchestrateur, qui n'a alors plus besoin de la
clé Groq ; le profil de sujet est lu par le service à un chemin qu'il construit lui-même."""

import json

import httpx
from fastapi.testclient import TestClient
from pydantic import SecretStr

from conftest import authenticated_app as create_app
from sciforecast.config import Settings
from sciforecast.services import analysis as analysis_service
from sciforecast.services import synthesis as synthesis_service

SID = "20261210T101010Z-abcdef"
H = {"X-Internal-Token": "interne"}


def settings(data, **kw):
    # aucune clé LLM : l'orchestrateur doit pouvoir s'en passer quand les services sont configurés
    return Settings(sciforecast_data_dir=data, openalex_api_key=SecretStr("k"), _env_file=None,
                    SCIFORECAST_INTERNAL_TOKEN="interne", llm_api_key=None, **kw)


def session(data):
    p = data / "corpus" / SID / "session.json"
    p.parent.mkdir(parents=True)
    p.write_text(json.dumps({"id": SID, "filters": {"query": '"federated learning" AND privacy'},
                             "status": "completed", "started_at": "x", "stats": {"retained": 1}}), encoding="utf-8")


def test_services_validate_and_require_token(tmp_path):
    a = TestClient(analysis_service.create_app(settings(tmp_path), step_runner=lambda a: (0, "")))
    s = TestClient(synthesis_service.create_app(settings(tmp_path), step_runner=lambda a: (0, "")))
    assert a.post(f"/fiches/{SID}", json={"limit": 5}).status_code == 401
    assert a.post(f"/fiches/{SID}", json={"limit": 500}, headers=H).status_code == 422
    assert a.post("/fiches/bad", json={}, headers=H).status_code == 422
    assert s.post(f"/synthesis/{SID}", json={"fiches_version": "../../etc"}, headers=H).status_code == 422
    assert s.post(f"/synthesis/{SID}", json={"fiches_version": "fiche-v4"}, headers=H).json()["code"] == 0


def test_orchestrator_without_llm_key_delegates_fiches_and_synthesis(tmp_path):
    session(tmp_path)
    a_calls, s_calls, orch_calls = [], [], []
    a = analysis_service.create_app(settings(tmp_path), step_runner=lambda x: a_calls.append(x) or (0, ""))
    s = synthesis_service.create_app(settings(tmp_path), step_runner=lambda x: s_calls.append(x) or (0, ""))

    async def route(request):  # un seul transport pour les deux services, aiguillé par l'hôte
        app = a if request.url.host == "analysis" else s
        return await httpx.ASGITransport(app=app).handle_async_request(request)

    class Router(httpx.AsyncBaseTransport):
        async def handle_async_request(self, request):
            return await route(request)

    orch = create_app(settings(tmp_path, SCIFORECAST_ANALYSIS_URL="http://analysis:8094",
                               SCIFORECAST_SYNTHESIS_URL="http://synthesis:8095"),
                      wait_jobs=True, step_runner=lambda x: orch_calls.append(x) or (0, ""),
                      service_transport=Router())
    job = TestClient(orch).post(f"/sessions/{SID}/pipeline", json={"steps": ["fiches", "synthesis"],
                                                                   "fiches_limit": 7}).json()
    assert job["status"] == "completed", job
    assert orch_calls == []
    assert a_calls == [["fiches", "--session", SID, "--limit", "7"]]
    topic = str(tmp_path / "topics" / f"{SID}.json")
    assert s_calls == [["synthesis", "--session", SID, "--fiches", "fiche-v4", "--topic", topic]]


def test_orchestrator_without_llm_key_or_service_refuses(tmp_path):
    session(tmp_path)
    c = TestClient(create_app(settings(tmp_path), wait_jobs=True, step_runner=lambda x: (0, "")))
    assert c.post(f"/sessions/{SID}/pipeline", json={"steps": ["fiches"]}).status_code == 422
