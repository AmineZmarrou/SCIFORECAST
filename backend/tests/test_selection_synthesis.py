"""Synthèse d'articles choisis : la sélection traverse l'ingestion, les fiches et la synthèse."""

import json
from datetime import datetime, timezone

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from sciforecast import cli
from conftest import authenticated_app as create_app
from sciforecast.config import Settings
from sciforecast.documents.extract import abstract_to_chunks
from sciforecast.documents.models import DocumentRecord
from sciforecast.models import AccessStatus, Paper
from sciforecast.synthesis.claims import ClaimRecord
from sciforecast.synthesis.fusion import Synthesis

SID = "20261230T100000Z-abcdef"
NOW = datetime(2026, 1, 1, tzinfo=timezone.utc)
PAPERS = [Paper(openalex_id=f"W{i}", title=f"T{i}", publication_year=2024, access_status=AccessStatus.ABSTRACT_ONLY,
                abstract=f"Abstract {i} about graphs.", rank=i, cited_by_count=10 * i, retrieved_at=NOW)
          for i in range(1, 6)]


def settings(data, **kw):
    return Settings(sciforecast_data_dir=data, _env_file=None, **kw)


@pytest.fixture
def data(tmp_path):
    corpus = tmp_path / "corpus" / SID
    corpus.mkdir(parents=True)
    (corpus / "papers.json").write_text(json.dumps([p.model_dump(mode="json") for p in PAPERS]), encoding="utf-8")
    (corpus / "session.json").write_text(json.dumps({
        "id": SID, "filters": {"query": "graphs", "year_start": 2020, "year_end": 2025}, "status": "completed",
        "started_at": "2026-12-30T10:00:00Z", "rules_version": 2, "stats": {"retained": 5}}), encoding="utf-8")
    return tmp_path


# --- commandes ----------------------------------------------------------------------------

def test_papers_option_is_validated():
    assert cli._parser().parse_args(["fiches", "--papers", " W1, W2,W1"]).papers == ["W1", "W2"]
    for bad in ("W1,abc", "../x", ","):
        with pytest.raises(SystemExit):
            cli._parser().parse_args(["synthesis", "--papers", bad])


def test_ingest_only_the_selection(data, monkeypatch):
    seen = {}
    monkeypatch.setattr("sciforecast.documents.ingest.ingest_session",
                        lambda papers, *a, **k: seen.setdefault("ids", [p.openalex_id for p in papers]) and {})
    monkeypatch.setattr(cli, "_open_index", lambda s: type("I", (), {"count": lambda self: 0})())
    assert cli.run_ingest(settings(data), SID, limit=1, paper_ids=["W4", "W2"]) == 0
    assert seen["ids"] == ["W2", "W4"]  # la limite ne s'applique pas à une sélection


def ingested(data, ids):
    docs = data / "documents" / SID
    docs.mkdir(parents=True, exist_ok=True)
    (docs / "documents.jsonl").write_text("".join(
        DocumentRecord(paper_id=p, content_level="abstract", retrieval_status="not_attempted",
                       retrieved_at=NOW).model_dump_json() + "\n" for p in ids), encoding="utf-8")
    (docs / "chunks.jsonl").write_text("".join(
        c.model_dump_json() + "\n" for p in ids for c in abstract_to_chunks(p, f"Abstract of {p}.", 1200, 200)),
        encoding="utf-8")


def test_fiches_only_for_the_selection(data, monkeypatch):
    ingested(data, ["W1", "W2", "W3", "W4", "W5"])
    done = []

    def fake(paper, *a, **k):
        done.append(paper.openalex_id)
        from sciforecast.llm.client import LLMError
        raise LLMError("simulé")

    monkeypatch.setattr("sciforecast.analysis.fiche.generate_fiche", fake)
    monkeypatch.setattr(cli, "_search_index", lambda s: None)
    s = settings(data, GROQ_API_KEY=SecretStr("k"))
    args = cli._parser().parse_args(["fiches", "--session", SID, "--limit", "20", "--papers", "W5,W2"])
    cli._fiches(args, s)
    assert sorted(done) == ["W2", "W5"]


def test_fiches_selection_already_done_is_not_an_error(data, monkeypatch, capsys):
    ingested(data, ["W1", "W2"])
    from sciforecast.analysis.fiche import PROMPT_VERSION

    out = data / "fiches" / SID / PROMPT_VERSION
    out.mkdir(parents=True)
    monkeypatch.setattr("sciforecast.cli.select_fiches", lambda *a, **k: [])
    s = settings(data, GROQ_API_KEY=SecretStr("k"))
    for p in ("W1", "W2"):
        (out / f"{p}.json").write_text("{}", encoding="utf-8")
    assert cli._fiches(cli._parser().parse_args(["fiches", "--session", SID, "--papers", "W1,W2"]), s) == 0
    assert "existent déjà" in capsys.readouterr().out
    (out / "W2.json").unlink()
    assert cli._fiches(cli._parser().parse_args(["fiches", "--session", SID, "--papers", "W1,W2"]), s) == 0
    assert "sans fiche possible" in capsys.readouterr().err


def claim(pid):
    return ClaimRecord(claim_id=f"{pid}#01", paper_id=pid, title="T", year=2024, field="results", kind="result",
                       statement=f"{pid} reports something.", quotes=["q"], chunk_ids=[f"{pid}:c0001"])


def run_synthesis(data, monkeypatch, papers):
    from sciforecast.analysis.fiche import PROMPT_VERSION

    (data / "fiches" / SID / PROMPT_VERSION).mkdir(parents=True, exist_ok=True)
    seen = {}
    monkeypatch.setattr("sciforecast.synthesis.claims.load_claims", lambda d, **kw: [claim(p) for p in ("W1", "W2", "W3")])
    monkeypatch.setattr(cli, "_dense_embedder", lambda s: type("E", (), {
        "embed_documents": lambda self, t: [[1.0, float(i)] for i in range(len(t))]})())

    def fake_build(session, version, claims, *a, **k):
        seen["papers"] = sorted({c.paper_id for c in claims})
        return Synthesis(session_id=session, fiches_version=version, themes=[], unassigned_claim_ids=[],
                         description_claim_ids=[], duplicate_claim_ids={}, papers_total=len(seen["papers"]),
                         papers_in_themes=0, writer_model="w", validator_model="c", generated_at=NOW)

    monkeypatch.setattr("sciforecast.synthesis.fusion.build_synthesis", fake_build)
    s = settings(data, GROQ_API_KEY=SecretStr("k"), llm_critic_model="c")
    argv = ["synthesis", "--session", SID, "--fiches", PROMPT_VERSION] + (["--papers", papers] if papers else [])
    return cli._synthesis(cli._parser().parse_args(argv), s), seen


def test_synthesis_of_the_selection_keeps_the_previous_one(data, monkeypatch):
    code, seen = run_synthesis(data, monkeypatch, "W3,W1")
    out = data / "synthesis" / SID
    assert code == 0 and seen["papers"] == ["W1", "W3"]
    assert json.loads((out / "synthesis.json").read_text(encoding="utf-8"))["selected_paper_ids"] == ["W3", "W1"]
    code, seen = run_synthesis(data, monkeypatch, None)  # nouvelle synthèse : la précédente est conservée
    assert code == 0 and seen["papers"] == ["W1", "W2", "W3"]
    assert json.loads((out / "synthesis.json").read_text(encoding="utf-8"))["selected_paper_ids"] is None
    history = list((out / "history").glob("*/synthesis.json"))
    assert len(history) == 1 and json.loads(history[0].read_text(encoding="utf-8"))["selected_paper_ids"] == ["W3", "W1"]


def test_synthesis_needs_two_selected_papers_with_a_fiche(data, monkeypatch, capsys):
    code, _ = run_synthesis(data, monkeypatch, "W1,W9")
    assert code == 2 and "1 article(s) sélectionné(s) sur 2" in capsys.readouterr().err


# --- orchestrateur ------------------------------------------------------------------------

def recorder():
    calls = []

    def run(argv):
        calls.append(argv)
        return 0
    return run, calls


def client(data, run, **kw):
    s = settings(data, openalex_api_key=SecretStr("k"), llm_api_key=SecretStr("K"), llm_critic_model="c", **kw)
    return TestClient(create_app(s, wait_jobs=True, step_runner=run))


def test_pipeline_passes_the_selection_to_every_step(data):
    run, calls = recorder()
    r = client(data, run).post(f"/sessions/{SID}/pipeline", json={
        "steps": ["ingest", "fiches", "synthesis"], "fiches_limit": 20, "paper_ids": ["W3", "W1", "W3"]})
    assert r.status_code == 202 and r.json()["status"] == "completed"
    assert all(a[-2:] == ["--papers", "W3,W1"] for a in calls) and len(calls) == 3
    assert calls[1][:5] == ["fiches", "--session", SID, "--limit", "2"]  # une fiche par article choisi


@pytest.mark.parametrize(("ids", "status"), [
    (["W1"], 422), (["W1", "W1"], 422), (["W1", "W99"], 422), ([f"W{i}" for i in range(21)], 422),
    (["W1", "x"], 422), (["W1", "W2"], 202)])
def test_selection_is_validated(data, ids, status):
    run, _ = recorder()
    r = client(data, run).post(f"/sessions/{SID}/pipeline", json={"steps": ["synthesis"], "paper_ids": ids})
    assert r.status_code == status


def test_services_receive_the_selection(data):
    from sciforecast.services import synthesis as synthesis_service

    calls = []
    svc = synthesis_service.create_app(settings(data, SCIFORECAST_INTERNAL_TOKEN="i"),
                                       step_runner=lambda argv: calls.append(argv) or (0, ""))
    orch = create_app(settings(data, openalex_api_key=SecretStr("k"), SCIFORECAST_INTERNAL_TOKEN="i",
                               SCIFORECAST_SYNTHESIS_URL="http://synthesis:8095"),
                      wait_jobs=True, service_transport=httpx.ASGITransport(app=svc))
    r = TestClient(orch).post(f"/sessions/{SID}/pipeline", json={"steps": ["synthesis"], "paper_ids": ["W2", "W4"]})
    assert r.json()["status"] == "completed", r.json()
    assert calls[0][calls[0].index("--papers") + 1] == "W2,W4"
