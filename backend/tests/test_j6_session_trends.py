"""Tendances propres à une session lancée depuis l'API : profil déduit d'OpenAlex, dossier par session."""

import json

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from conftest import authenticated_app as create_app
from sciforecast.config import Settings
from sciforecast.connectors.openalex import OpenAlexClient
from sciforecast.report.pdf import build_html, load_inputs
from sciforecast.topics import infer_profile, query_terms

SID = "20261212T115445Z-9a5dd8"
SESSION = {"id": SID, "filters": {"query": '"federated learning" AND privacy', "year_start": 2017, "year_end": 2025},
           "status": "completed", "started_at": "x", "stats": {"retained": 1}, "source": "openalex",
           "request_filter": "f", "errors": []}


def groups(url: str) -> dict:
    if "primary_topic.subfield.id" in url:
        return {"meta": {"count": 9}, "group_by": [
            {"key": "https://openalex.org/subfields/1705", "key_display_name": "Computer Networks", "count": 300},
            {"key": "https://openalex.org/subfields/1702", "key_display_name": "Artificial Intelligence", "count": 500},
            {"key": "unknown", "key_display_name": "?", "count": 900}]}
    return {"meta": {"count": 9}, "group_by": [
        {"key": "https://openalex.org/T10764", "key_display_name": "Privacy-Preserving Technologies", "count": 50},
        {"key": "https://openalex.org/T11", "key_display_name": "Federated Learning Systems", "count": 40},
        {"key": "https://openalex.org/T12", "key_display_name": "Medical imaging", "count": 30}]}


def mock_client():
    return OpenAlexClient(transport=httpx.MockTransport(lambda r: httpx.Response(200, json=groups(str(r.url)))),
                          sleep=lambda s: None)


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")


def test_query_terms():
    assert query_terms('"federated learning" AND privacy') == ["federated learning", "privacy"]
    assert query_terms('"explainable AI" OR XAI') == ["explainable ai", "xai"]


def test_infer_profile_picks_most_frequent_subfield():
    p = infer_profile(mock_client(), SESSION)
    assert p.reference_subfield == "1702" and p.reference_label == "Artificial Intelligence"
    assert p.excluded_keywords == ["federated-learning", "privacy"]
    assert p.excluded_topics == ["T10764", "T11"] and p.query == SESSION["filters"]["query"]


@pytest.fixture
def data(tmp_path):
    write(tmp_path / "corpus" / SID / "session.json", SESSION)
    write(tmp_path / "trends" / "trends.json", {"series": {"query": '"explainable AI"', "points": [], "notes": []},
          "chosen_model": "drift", "chosen_reason": "r", "scores": [], "forecast": [], "baseline_forecast": []})
    write(tmp_path / "trends" / "scenarios.json", {"made_on": "x", "base_year": 2025, "base_share": 0.02,
                                                   "check_dates": {}, "scenarios": []})
    return tmp_path


def api(data, runner):
    s = Settings(sciforecast_data_dir=data, openalex_api_key=SecretStr("k"), _env_file=None)
    return TestClient(create_app(s, client_factory=mock_client, wait_jobs=True, step_runner=runner))


def test_trends_step_writes_profile_then_runs_trends_and_keywords(data):
    calls = []

    def run(argv):
        calls.append(argv)
        return 0, ""
    job = api(data, run).post(f"/sessions/{SID}/pipeline", json={"steps": ["trends"]}).json()
    assert job["status"] == "completed", job
    out = data / "trends" / SID
    assert [c[0] for c in calls] == ["trends", "keywords"]
    assert calls[0] == ["trends", "--topic", str(out / "profile.json"), "--out-dir", str(out)]
    assert json.loads((out / "profile.json").read_text(encoding="utf-8"))["reference_subfield"] == "1702"


def test_forecasts_use_session_trends_when_present(data):
    c = api(data, lambda argv: (0, ""))
    f = c.get(f"/sessions/{SID}/forecasts").json()
    assert f["same_query"] is False and f["inferred_profile"] is False   # pilote par défaut
    own = data / "trends" / SID
    write(own / "trends.json", {"series": {"query": SESSION["filters"]["query"], "points": [], "notes": []},
          "chosen_model": "naive", "chosen_reason": "r", "scores": [], "forecast": [], "baseline_forecast": []})
    write(own / "keywords.json", {"keywords": {"emerging": [], "declining": []}})
    infer = infer_profile(mock_client(), SESSION)
    (own / "profile.json").write_text(infer.model_dump_json(), encoding="utf-8")
    f = c.get(f"/sessions/{SID}/forecasts").json()
    assert f["same_query"] is True and f["inferred_profile"] is True
    assert f["reference_label"] == "Artificial Intelligence" and f["keywords"] == {"keywords": {"emerging": [], "declining": []}}


def test_report_uses_session_trends_and_hides_pilot_scenarios(data):
    write(data / "corpus" / SID / "papers.json", [])
    own = data / "trends" / SID
    write(own / "trends.json", {"series": {"query": SESSION["filters"]["query"], "points": [], "notes": []},
          "scores": [], "forecast": [], "chosen_reason": "r"})
    (own / "profile.json").write_text(infer_profile(mock_client(), SESSION).model_dump_json(), encoding="utf-8")
    html = build_html(load_inputs(data, SID, "fiche-v4"))
    assert "autre requête" not in html and "Artificial Intelligence" in html and "1702" in html
    assert "seul le sujet pilote en a" in html


def test_trends_step_failure_is_reported(data):
    job = api(data, lambda argv: (1, "HTTP 429 rate limit")).post(
        f"/sessions/{SID}/pipeline", json={"steps": ["trends"]}).json()
    assert job["status"] == "failed" and "quota" in job["errors"][0]
