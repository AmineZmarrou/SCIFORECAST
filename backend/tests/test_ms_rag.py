"""rag-service : recherche et embeddings distants identiques aux locaux ; ingestion confiée par l'orchestrateur."""

import json

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from qdrant_client import QdrantClient

from conftest import authenticated_app as create_app
from sciforecast.config import Settings
from sciforecast.documents.extract import abstract_to_chunks
from sciforecast.index.qdrant_index import ChunkIndex
from sciforecast.index.remote import RagError, RemoteDense, RemoteIndex
from sciforecast.services import rag as rag_service
from test_j2_documents import FakeDense, FakeSparse

SID = "20261210T101010Z-abcdef"
H = {"X-Internal-Token": "interne"}


def settings(data, **kw):
    return Settings(sciforecast_data_dir=data, openalex_api_key=SecretStr("k"), _env_file=None,
                    SCIFORECAST_INTERNAL_TOKEN="interne", **kw)


@pytest.fixture
def index():
    idx = ChunkIndex(QdrantClient(":memory:"), FakeDense(), FakeSparse())
    idx.upsert(abstract_to_chunks("W1", "SHAP explanations are unstable. SHAP stability matters.", 1200, 0)
               + abstract_to_chunks("W2", "LIME is used in medical imaging. Medical doctors trust LIME.", 1200, 0))
    return idx


def test_remote_search_and_embed_match_local(index, tmp_path):
    svc = rag_service.create_app(settings(tmp_path), index_factory=lambda: index)
    remote = RemoteIndex("http://rag:8093", "interne", transport=httpx.ASGITransport(app=svc))
    for q, papers in (("SHAP stability", None), ("medical LIME", ["W2"]), ("medical", ["W1"])):
        local = [(h.chunk.chunk_id, h.score, h.chunk.text) for h in index.search(q, limit=5, paper_ids=papers)]
        dist = [(h.chunk.chunk_id, h.score, h.chunk.text) for h in remote.search(q, limit=5, paper_ids=papers)]
        assert dist == local and local
    texts = ["SHAP lime", "medical"]
    assert remote.dense.embed_documents(texts) == FakeDense().embed_documents(texts)


def test_service_auth_and_validation(index, tmp_path):
    c = TestClient(rag_service.create_app(settings(tmp_path), index_factory=lambda: index))
    assert c.post("/search", json={"query": "x"}).status_code == 401
    assert c.post("/search", json={"query": "x", "paper_ids": ["../etc"]}, headers=H).status_code == 422
    assert c.post("/search", json={"query": "", "limit": 3}, headers=H).status_code == 422
    assert c.post("/embed", json={"texts": []}, headers=H).status_code == 422
    assert c.post("/ingest/bad", json={}, headers=H).status_code == 422


def test_remote_errors_are_raised_cleanly(tmp_path):
    def down(req):
        raise httpx.ConnectError("refusé")
    remote = RemoteIndex("http://rag:8093", "interne", transport=httpx.MockTransport(down))
    with pytest.raises(RagError, match="indisponible"):
        remote.search("x")
    bad = RemoteDense("http://rag:8093", "faux", transport=httpx.MockTransport(lambda r: httpx.Response(401)))
    with pytest.raises(RagError, match="401"):
        bad.embed_documents(["a"])


def test_orchestrator_delegates_ingestion(tmp_path):
    (tmp_path / "corpus" / SID).mkdir(parents=True)
    (tmp_path / "corpus" / SID / "session.json").write_text(json.dumps(
        {"id": SID, "filters": {"query": "q"}, "status": "completed", "started_at": "x", "stats": {"retained": 1}}),
        encoding="utf-8")
    svc_calls = []
    svc = rag_service.create_app(settings(tmp_path), index_factory=lambda: None,
                                 step_runner=lambda a: svc_calls.append(a) or (0, ""))
    orch_calls = []
    orch = create_app(settings(tmp_path, SCIFORECAST_RAG_URL="http://rag:8093"), wait_jobs=True,
                      step_runner=lambda a: orch_calls.append(a) or (0, ""),
                      service_transport=httpx.ASGITransport(app=svc))
    job = TestClient(orch).post(f"/sessions/{SID}/pipeline", json={"steps": ["ingest"], "ingest_limit": 12}).json()
    assert job["status"] == "completed", job
    assert svc_calls == [["ingest", "--session", SID, "--limit", "12"]] and orch_calls == []


def test_cancel_reaches_rag_service_through_shared_state(tmp_path, monkeypatch):
    from datetime import datetime, timezone

    from sciforecast.api.jobs import JobRunner
    from sciforecast.documents.ingest import load_documents
    from sciforecast.models import AccessStatus, Paper
    from test_j2_documents import CountingIndex

    corpus = tmp_path / "corpus" / SID
    corpus.mkdir(parents=True)
    (corpus / "session.json").write_text(json.dumps(
        {"id": SID, "filters": {"query": "q"}, "status": "completed", "started_at": "x", "stats": {"retained": 4}}),
        encoding="utf-8")
    now = datetime(2026, 1, 1, tzinfo=timezone.utc)
    papers = [Paper(openalex_id=f"W{i}", title=f"P{i}", publication_year=2024, access_status=AccessStatus.ABSTRACT_ONLY,
                    rank=i, retrieved_at=now, abstract=f"Abstract {i} about SHAP stability.").model_dump(mode="json")
              for i in range(1, 5)]
    (corpus / "papers.json").write_text(json.dumps(papers), encoding="utf-8")

    idx = CountingIndex()
    monkeypatch.setattr("sciforecast.cli._open_index", lambda _s: idx)

    runner = JobRunner(tmp_path / "jobs")
    seen_job_ids = []

    def cancel_reader(jid):
        seen_job_ids.append(jid)
        if len(seen_job_ids) >= 3:
            runner.cancel(jid)
        return runner.get(jid).cancel_requested

    svc = rag_service.create_app(settings(tmp_path), cancel_reader=cancel_reader)
    orch = create_app(settings(tmp_path, SCIFORECAST_RAG_URL="http://rag:8093"), job_runner=runner, wait_jobs=True,
                      service_transport=httpx.ASGITransport(app=svc))
    job = TestClient(orch).post(f"/sessions/{SID}/pipeline", json={"steps": ["ingest", "trends"], "ingest_limit": 4}).json()
    assert job["status"] == "cancelled", job
    assert any("annulé" in p for p in job["progress"]) and not any("échec" in p for p in job["progress"])
    assert seen_job_ids and all(jid == job["id"] for jid in seen_job_ids)
    assert 0 < len(load_documents(tmp_path / "documents" / SID)) < 4
