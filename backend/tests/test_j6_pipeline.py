"""J6 : traitements ingestion / fiches / synthèse lancés depuis l'API (ordre, échec, annulation, sessions figées)."""

import json

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from conftest import authenticated_app as create_app
from sciforecast.config import PILOT_SESSION_ID, Settings

SID = "20261210T101010Z-abcdef"


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")


@pytest.fixture
def data(tmp_path):
    for sid in (SID, PILOT_SESSION_ID):
        write(tmp_path / "corpus" / sid / "session.json",
              {"id": sid, "filters": {"query": "q"}, "status": "completed", "started_at": "x", "stats": {"retained": 1}})
    return tmp_path


def client(data, runner, llm_key="K", wait=True):
    s = Settings(sciforecast_data_dir=data, openalex_api_key=SecretStr("k"), _env_file=None,
                 llm_api_key=SecretStr(llm_key) if llm_key else None, llm_critic_model="critic")
    return TestClient(create_app(s, wait_jobs=wait, step_runner=runner))


def recorder(codes=None):
    calls = []

    def run(argv):
        calls.append(argv)
        return (codes or {}).get(argv[0], 0)
    return run, calls


def test_steps_run_in_canonical_order(data):
    run, calls = recorder()
    r = client(data, run).post(f"/sessions/{SID}/pipeline", json={"steps": ["synthesis", "ingest", "fiches"],
                                                                 "ingest_limit": 30, "fiches_limit": 5})
    assert r.status_code == 202
    job = r.json()
    assert job["status"] == "completed" and job["kind"] == "pipeline"
    assert [a[0] for a in calls] == ["ingest", "fiches", "synthesis"]
    assert calls[0] == ["ingest", "--session", SID, "--limit", "30"]
    assert calls[1] == ["fiches", "--session", SID, "--limit", "5"]
    assert calls[2][:5] == ["synthesis", "--session", SID, "--fiches", "fiche-v4"] and calls[2][5] == "--topic"
    assert job["progress"][-1] == "3/3 synthèse : terminé"


def test_synthesis_uses_the_session_topic(data):
    from sciforecast.topics import load_profile
    from sciforecast.synthesis.fusion import themes_prompt

    write(data / "corpus" / SID / "session.json",
          {"id": SID, "filters": {"query": '"Data & AI" OR "data science"'}, "status": "completed",
           "started_at": "x", "stats": {"retained": 1}})
    run, calls = recorder()
    client(data, run).post(f"/sessions/{SID}/pipeline", json={"steps": ["synthesis"]})
    profile = load_profile(calls[0][calls[0].index("--topic") + 1])
    assert profile.domain_en == "Data & AI OR data science" and profile.query == '"Data & AI" OR "data science"'
    prompt = themes_prompt(profile)
    assert "Data & AI OR data science" in prompt and "explainable" not in prompt.lower()


def test_failure_stops_the_chain(data):
    run, calls = recorder({"fiches": 1})
    job = client(data, run).post(f"/sessions/{SID}/pipeline", json={"steps": ["ingest", "fiches", "synthesis"]}).json()
    assert job["status"] == "partial" and [a[0] for a in calls] == ["ingest", "fiches"]
    assert "fiches scientifiques" in job["errors"][0]
    run, _ = recorder({"ingest": 2})
    assert client(data, run).post(f"/sessions/{SID}/pipeline", json={"steps": ["ingest"]}).json()["status"] == "failed"


def test_failure_cause_is_explained_without_secrets(data):
    def run(argv):
        return 1, ('[1/5] W1 : ÉCHEC LLM (HTTP 403 : {"error":{"message":"Access denied. Please check your network '
                   'settings."}})\n')
    job = client(data, run).post(f"/sessions/{SID}/pipeline", json={"steps": ["fiches"]}).json()
    assert job["status"] == "failed" and "coupez le VPN" in job["errors"][0]


def test_explain_failure():
    from sciforecast.api.app import explain_failure

    assert "quota" in explain_failure("LLM HTTP 429 rate limit")
    assert "GROQ_API_KEY" in explain_failure("HTTP 401 : invalid_api_key")
    assert "ingestion" in explain_failure("Lancez d'abord : python -m sciforecast.cli ingest")
    other = explain_failure("ligne 1\nErreur bizarre avec Bearer abc123secret et gsk_ABCDEFGHIJKLMNOP\n")
    assert "abc123secret" not in other and "gsk_ABCDEFGH" not in other and "Erreur bizarre" in other
    assert explain_failure("") == "voir le journal du serveur"


def test_default_runner_captures_stderr(capsys):
    from sciforecast.api.app import default_step_runner

    code, err = default_step_runner(["backtest"])  # sans données : message d'erreur sur stderr
    assert isinstance(code, int)
    if code != 0:
        assert "trends" in err


def test_audited_sessions_are_frozen(data):
    run, calls = recorder()
    c = client(data, run)
    assert c.post(f"/sessions/{PILOT_SESSION_ID}/pipeline", json={"steps": ["ingest"]}).status_code == 409
    (data / "fiches" / SID / "fiche-v5").mkdir(parents=True)
    assert c.post(f"/sessions/{SID}/pipeline", json={"steps": ["ingest"]}).status_code == 409
    assert calls == []


def test_validation(data):
    run, calls = recorder()
    c = client(data, run)
    assert c.post(f"/sessions/{SID}/pipeline", json={"steps": []}).status_code == 422
    assert c.post(f"/sessions/{SID}/pipeline", json={"steps": ["rm -rf"]}).status_code == 422
    assert c.post(f"/sessions/{SID}/pipeline", json={"steps": ["fiches"], "fiches_limit": 500}).status_code == 422
    assert c.post("/sessions/bad/pipeline", json={"steps": ["ingest"]}).status_code == 422
    assert c.post("/sessions/20200101T000000Z-aaaaaa/pipeline", json={"steps": ["ingest"]}).status_code == 404
    no_llm = client(data, run, llm_key=None)
    assert no_llm.post(f"/sessions/{SID}/pipeline", json={"steps": ["fiches"]}).status_code == 422
    assert no_llm.post(f"/sessions/{SID}/pipeline", json={"steps": ["ingest"]}).status_code == 202
    assert [a[0] for a in calls] == ["ingest"]


def test_cancel_between_steps(data):
    import threading

    started, release = threading.Event(), threading.Event()
    calls = []

    def run(argv):
        calls.append(argv[0])
        started.set()
        release.wait(5)
        return 0

    c = client(data, run, wait=False)
    job = c.post(f"/sessions/{SID}/pipeline", json={"steps": ["ingest", "fiches"]}).json()
    assert started.wait(5)
    c.post(f"/jobs/{job['id']}/cancel")
    release.set()
    for _ in range(100):
        j = c.get(f"/jobs/{job['id']}").json()
        if j["finished_at"]:
            break
        threading.Event().wait(0.05)
    assert j["status"] == "cancelled" and calls == ["ingest"]


def test_api_session_uses_prompt_version_fiches(data):
    write(data / "corpus" / SID / "papers.json", [{"openalex_id": "W1", "title": "A", "access_status": "full_text"}])
    write(data / "fiches" / SID / "fiche-v4" / "W1.json", {"paper_id": "W1", "content": {}})
    run, _ = recorder()
    r = client(data, run).get("/papers/W1/analysis", params={"session_id": SID}).json()
    assert r["status"] == "disponible" and r["fiches_version"] == "fiche-v4"
