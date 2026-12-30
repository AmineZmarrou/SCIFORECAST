"""Avancement des étapes longues : fichiers écrits par les fiches et la synthèse, lus par l'orchestrateur."""

import json
from datetime import datetime, timezone

from fastapi.testclient import TestClient
from pydantic import SecretStr

from sciforecast import progress
from conftest import authenticated_app as create_app
from sciforecast.config import Settings
from sciforecast.documents.extract import abstract_to_chunks
from sciforecast.documents.models import DocumentRecord
from sciforecast.llm.client import LLMError
from sciforecast.models import AccessStatus, Paper

SID = "20261228T000000Z-abcdef"


def settings(data, **kw):
    return Settings(sciforecast_data_dir=data, _env_file=None, **kw)


def test_write_is_atomic_and_read_is_tolerant(tmp_path):
    path = tmp_path / "x" / progress.FILE
    progress.write(path, {"done": 2})
    assert progress.read(path)["done"] == 2 and "updated_at" in progress.read(path)
    assert not path.with_suffix(".tmp").exists()
    path.write_text("{coupé", encoding="utf-8")
    assert progress.read(path) is None and progress.read(tmp_path / "absent.json") is None


def test_api_route(tmp_path):
    progress.write(tmp_path / "fiches" / SID / progress.FILE, {"step": "fiches", "done": 3, "total": 20})
    c = TestClient(create_app(settings(tmp_path)))
    r = c.get(f"/sessions/{SID}/pipeline/progress").json()
    assert r["fiches"]["done"] == 3 and r["synthesis"] is None
    assert c.get("/sessions/..%2Fx/pipeline/progress").status_code in (404, 422)


def test_synthesis_announces_its_passes(monkeypatch):
    import test_j3_synthesis as t
    from sciforecast.synthesis.fusion import SYNTHESIS_PASSES, build_synthesis

    seen = []
    monkeypatch.setattr(t, "build_synthesis", lambda *a, **k: build_synthesis(*a, **k, on_progress=seen.append))
    t.run_pipeline()  # mêmes réponses simulées que les tests de la synthèse
    labels = list(dict.fromkeys(p["label"] for p in seen))
    assert labels == [p for p in SYNTHESIS_PASSES if p in labels] and len(labels) >= 7
    assert {p["total"] for p in seen} == {len(SYNTHESIS_PASSES)}
    assert "thème 1 / 2" in [p["detail"] for p in seen]


def test_fiches_loop_reports_each_article(tmp_path, monkeypatch):
    from sciforecast import cli

    corpus, docs = tmp_path / "corpus" / SID, tmp_path / "documents" / SID
    corpus.mkdir(parents=True)
    docs.mkdir(parents=True)
    now = datetime(2026, 1, 1, tzinfo=timezone.utc)
    papers = [Paper(openalex_id=f"W{i}", title=f"T{i}", publication_year=2024, access_status=AccessStatus.ABSTRACT_ONLY,
                    abstract=f"Abstract {i} about graphs.", rank=i, retrieved_at=now) for i in (1, 2, 3)]
    (corpus / "papers.json").write_text(json.dumps([p.model_dump(mode="json") for p in papers]), encoding="utf-8")
    (corpus / "session.json").write_text(json.dumps({"rules_version": 2, "filters": {}}), encoding="utf-8")
    (docs / "documents.jsonl").write_text("".join(
        DocumentRecord(paper_id=p.openalex_id, content_level="abstract", retrieval_status="not_attempted",
                       retrieved_at=now).model_dump_json() + "\n" for p in papers), encoding="utf-8")
    (docs / "chunks.jsonl").write_text("".join(
        c.model_dump_json() + "\n" for p in papers for c in abstract_to_chunks(p.openalex_id, p.abstract, 1200, 200)),
        encoding="utf-8")
    seen = []
    real_write = progress.write
    monkeypatch.setattr(progress, "write", lambda path, data: (seen.append(data), real_write(path, data)))
    monkeypatch.setattr(cli, "_search_index", lambda s: None)

    def fail(*a, **k):
        raise LLMError("quota")

    monkeypatch.setattr("sciforecast.analysis.fiche.generate_fiche", fail)
    s = settings(tmp_path, GROQ_API_KEY=SecretStr("k"))
    args = cli._parser().parse_args(["fiches", "--session", SID, "--limit", "2"])
    assert cli._fiches(args, s) == 1
    assert [(d["state"], d["done"], d["total"]) for d in seen] == [("running", 0, 2), ("running", 1, 2),
                                                                     ("running", 2, 2), ("done", 2, 2)]
    assert progress.read(tmp_path / "fiches" / SID / progress.FILE)["failures"] == 2
