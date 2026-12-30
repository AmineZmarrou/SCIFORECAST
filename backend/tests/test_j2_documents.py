from datetime import datetime, timezone

import httpx
import pymupdf
import pytest
from qdrant_client import QdrantClient, models

from sciforecast.documents.extract import abstract_to_chunks, blocks_to_chunks, pdf_to_blocks, split_text
from sciforecast.documents.fetch import fetch_document
from sciforecast.documents.ingest import process_paper
from sciforecast.index.qdrant_index import ChunkIndex
from sciforecast.models import AccessStatus, Paper

NOW = datetime(2026, 1, 1, tzinfo=timezone.utc)
FILLER = "Explainable models help users understand predictions. " * 12


def make_paper(pid="W1", access=AccessStatus.FULL_TEXT, **kw) -> Paper:
    base = dict(openalex_id=pid, title="A paper", publication_year=2021, access_status=access, rank=1,
                retrieved_at=NOW, abstract="We study SHAP explanations. Results show instability.",
                pdf_url="https://repo.example/paper.pdf")
    base.update(kw)
    return Paper(**base)


def make_pdf(tmp_path, pages: list[str]) -> bytes:
    doc = pymupdf.open()
    for text in pages:
        page = doc.new_page()
        page.insert_textbox(pymupdf.Rect(40, 40, 560, 800), text, fontsize=8)
    path = tmp_path / "src.pdf"
    doc.save(path)
    doc.close()
    return path.read_bytes()


# --- extraction et découpage (F06) --------------------------------------------

def test_sections_detected_and_references_dropped(tmp_path):
    pdf = make_pdf(tmp_path, [
        f"1 Introduction\n{FILLER}\n2 Methods\nWe train a gradient boosting model.\n{FILLER}",
        f"3 Results\nSHAP values were unstable across seeds.\n{FILLER}\nReferences\n[1] Lundberg 2017. SECRET-REF",
    ])
    path = tmp_path / "a.pdf"
    path.write_bytes(pdf)
    blocks, n_pages = pdf_to_blocks(str(path))
    assert n_pages == 2
    sections = [b.section for b in blocks]
    assert sections[:3] == ["introduction", "methods", "results"]
    assert all("SECRET-REF" not in b.text for b in blocks)
    chunks = blocks_to_chunks("W1", blocks, "full_text", size=400, overlap=50)
    assert chunks[0].chunk_id == "W1:c0001"
    assert len({c.chunk_id for c in chunks}) == len(chunks)
    results = [c for c in chunks if c.section == "results"]
    assert results and results[0].page_start == 2


def test_chunk_pages_follow_text_across_pages():
    from sciforecast.documents.extract import Block

    blocks = [Block("results", p, f"Page {p} text. " + "Filler sentence here. " * 30) for p in (3, 4, 5)]
    chunks = blocks_to_chunks("W1", blocks, "full_text", size=300, overlap=0)
    for c in chunks:
        shown = {int(w) for w in c.text.replace(".", " ").split() if w.isdigit()}
        assert shown <= set(range(c.page_start, c.page_end + 1)), (c.page_start, c.page_end, shown)
    assert chunks[0].page_start == 3 and chunks[-1].page_end == 5
    assert any(c.page_start == 4 for c in chunks)


def test_split_text_overlap_and_bounds():
    text = " ".join(f"Sentence number {i} is here." for i in range(200))
    parts = split_text(text, size=300, overlap=50)
    assert all(len(p) <= 300 for p in parts)
    assert parts[0][-20:] != parts[1][:20]  # découpe avance
    assert "Sentence number 199" in parts[-1]


def test_control_characters_removed():
    from sciforecast.documents.extract import clean_text

    assert clean_text("87.12% 412 \x0320,000 Medium\x07 end\x00") == "87.12% 412 20,000 Medium end"


def test_abstract_chunks_have_no_page():
    chunks = abstract_to_chunks("W9", "Short abstract.", 1200, 200)
    assert len(chunks) == 1 and chunks[0].page_start is None and chunks[0].content_level == "abstract"


# --- récupération légale (F03, NF02) ------------------------------------------

def http_for(handler):
    return httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=True)


def test_closed_paper_is_never_downloaded(tmp_path):
    calls = []
    with http_for(lambda r: calls.append(r) or httpx.Response(200)) as http:
        doc = fetch_document(make_paper(access=AccessStatus.ABSTRACT_ONLY), http, tmp_path, 25)
    assert calls == []
    assert doc.retrieval_status == "not_attempted" and doc.content_level == "abstract"


def test_falls_back_to_repository_copy(tmp_path):
    pdf = make_pdf(tmp_path, [FILLER])
    tried = []

    def handler(req):
        tried.append(str(req.url))
        if "publisher" in req.url.host:
            return httpx.Response(403)
        return httpx.Response(200, content=pdf)

    paper = make_paper(pdf_url=None, oa_url="https://publisher.example/article",
                       oa_pdf_urls=["https://publisher.example/x.pdf", "https://eprints.example/x.pdf"])
    with http_for(handler) as http:
        doc = fetch_document(paper, http, tmp_path / "pdf", 25)
    assert doc.retrieval_status == "ok" and doc.source_url == "https://eprints.example/x.pdf"
    assert tried == ["https://publisher.example/x.pdf", "https://eprints.example/x.pdf"]


def test_pdf_downloaded_and_hashed(tmp_path):
    pdf = make_pdf(tmp_path, [FILLER])
    with http_for(lambda r: httpx.Response(200, content=pdf, headers={"Content-Type": "application/pdf"})) as http:
        doc = fetch_document(make_paper(), http, tmp_path / "pdf", 25)
    assert doc.retrieval_status == "ok" and doc.content_level == "full_text"
    assert doc.sha256 and (tmp_path / "pdf" / "W1.pdf").exists()


def test_html_page_rejected_and_falls_back_to_abstract(tmp_path):
    with http_for(lambda r: httpx.Response(200, text="<html>landing</html>",
                                           headers={"Content-Type": "text/html"})) as http:
        doc = fetch_document(make_paper(), http, tmp_path, 25)
    assert doc.retrieval_status == "failed"
    assert doc.content_level == "abstract"
    assert "pas un PDF" in doc.retrieval_error


def test_oversized_pdf_rejected(tmp_path):
    big = b"%PDF-1.7\n" + b"0" * 2_000_000
    with http_for(lambda r: httpx.Response(200, content=big)) as http:
        doc = fetch_document(make_paper(), http, tmp_path, max_mb=1)
    assert doc.retrieval_status == "failed" and "trop gros" in doc.retrieval_error


def test_missing_abstract_never_triggers_download(tmp_path):
    with http_for(lambda r: pytest.fail("Aucune requête sans résumé")) as http:
        doc, chunks = process_paper(make_paper(abstract=None), http, tmp_path, 25, 1200, 200)
    assert doc.content_level == "none" and chunks == []


def test_process_paper_ignores_open_pdf_even_for_legacy_call(tmp_path):
    paper = make_paper()
    with http_for(lambda r: pytest.fail("Aucun téléchargement autorisé")) as http:
        doc, chunks = process_paper(paper, http, tmp_path, 25, 1200, 200, abstract_only=False)
    assert doc.content_level == "abstract" and doc.retrieval_status == "not_attempted"
    assert [c.text for c in chunks] == [paper.abstract]
    assert all(c.content_level == "abstract" for c in chunks)


# --- index hybride (F07) -------------------------------------------------------

class FakeDense:
    dim = 4
    VOCAB = ["shap", "lime", "medical", "stability"]

    def _v(self, t):
        t = t.lower()
        return [float(t.count(w)) + 0.01 for w in self.VOCAB]

    def embed_documents(self, texts):
        return [self._v(t) for t in texts]

    def embed_query(self, text):
        return self._v(text)


class FakeSparse:
    def _v(self, t):
        words = sorted({w.strip(".,").lower() for w in t.split()})
        return models.SparseVector(indices=[abs(hash(w)) % 10_000 for w in words], values=[1.0] * len(words))

    def embed_documents(self, texts):
        return [self._v(t) for t in texts]

    def embed_query(self, text):
        return self._v(text)


@pytest.fixture
def index():
    return ChunkIndex(QdrantClient(":memory:"), FakeDense(), FakeSparse())


def test_hybrid_search_and_paper_filter(index):
    a = abstract_to_chunks("W1", "SHAP explanations are unstable. SHAP stability matters.", 1200, 0)
    b = abstract_to_chunks("W2", "LIME is used in medical imaging. Medical doctors trust LIME.", 1200, 0)
    index.upsert(a + b)
    assert index.count() == 2
    assert index.search("SHAP stability", limit=1)[0].chunk.paper_id == "W1"
    assert index.search("medical LIME", limit=1)[0].chunk.paper_id == "W2"
    only_w2 = index.search("SHAP stability", limit=5, paper_ids=["W2"])
    assert {h.chunk.paper_id for h in only_w2} == {"W2"}


class CountingIndex(ChunkIndex):
    def __init__(self):
        super().__init__(QdrantClient(":memory:"), FakeDense(), FakeSparse())
        self.encoded = 0

    def upsert(self, chunks, batch=32):
        chunks = list(chunks)
        self.encoded += len(chunks)
        return super().upsert(chunks, batch)


def closed_papers(n):
    return [make_paper(f"W{i}", access=AccessStatus.ABSTRACT_ONLY, rank=i,
                       abstract=f"Abstract number {i} about SHAP stability.") for i in range(1, n + 1)]


def run_ingest(papers, out, index, **kw):
    from sciforecast.documents.ingest import ingest_session

    with http_for(lambda r: httpx.Response(404)) as http:
        return ingest_session(papers, out, out / "pdf", http, index, 25, 1200, 200, **kw)


def test_ingest_resumes_without_redoing_work(tmp_path):
    from sciforecast.documents.ingest import load_documents

    idx = CountingIndex()
    first = run_ingest(closed_papers(3), tmp_path, idx)
    assert first["papers"] == 3 and idx.encoded == 3
    second = run_ingest(closed_papers(5), tmp_path, idx)
    assert second["papers"] == 5 and idx.encoded == 5  # seuls W4 et W5 sont encodés
    assert [d.paper_id for d in load_documents(tmp_path)] == ["W1", "W2", "W3", "W4", "W5"]
    assert second["chunks"] == 5


def test_ingest_after_crash_redoes_only_unfinished_paper(tmp_path):
    """Fragments écrits mais article non marqué terminé : ils sont retirés puis refaits, sans doublon."""
    from sciforecast.documents.ingest import load_chunks

    idx = CountingIndex()
    run_ingest(closed_papers(2), tmp_path, idx)
    orphan = abstract_to_chunks("W3", "Partial abstract number 3 about SHAP stability.", 1200, 200)
    with (tmp_path / "chunks.jsonl").open("a", encoding="utf-8") as fh:
        fh.writelines(c.model_dump_json() + "\n" for c in orphan)
    stats = run_ingest(closed_papers(3), tmp_path, idx)
    assert stats["chunks"] == 3
    assert [c.chunk_id for c in load_chunks(tmp_path)["W3"]] == ["W3:c0001"]
    assert "Abstract number 3" in load_chunks(tmp_path)["W3"][0].text


def test_ingest_reuses_index_when_journal_lost(tmp_path):
    """Si le journal a été perdu mais que l'index est à jour, les fragments ne sont pas ré-encodés."""
    idx = CountingIndex()
    run_ingest(closed_papers(2), tmp_path, idx)
    (tmp_path / "documents.jsonl").unlink()
    run_ingest(closed_papers(2), tmp_path, idx)
    assert idx.encoded == 2 and idx.count() == 2


def test_metadata_change_updates_payload_without_reencoding():
    idx = CountingIndex()
    chunks = abstract_to_chunks("W1", "Some abstract about SHAP stability.", 1200, 0)
    idx.upsert(chunks)
    moved = [c.model_copy(update={"page_start": 7, "page_end": 8}) for c in chunks]
    assert idx.has_chunks(moved) is True
    assert idx.encoded == 1
    hit = idx.search("SHAP", limit=1)[0].chunk
    assert (hit.page_start, hit.page_end) == (7, 8)
    changed_text = [c.model_copy(update={"text": "Different text"}) for c in chunks]
    assert idx.has_chunks(changed_text) is False


def test_force_reprocesses_everything(tmp_path):
    idx = CountingIndex()
    run_ingest(closed_papers(2), tmp_path, idx)
    (tmp_path / "chunks.jsonl").unlink()
    stats = run_ingest(closed_papers(2), tmp_path, idx, force=True)
    assert stats["chunks"] == 2 and idx.count() == 2


def test_reindexing_paper_replaces_chunks(index):
    index.upsert(abstract_to_chunks("W1", "First version about SHAP.", 1200, 0))
    index.delete_paper("W1")
    index.upsert(abstract_to_chunks("W1", "Second version about LIME.", 1200, 0))
    assert index.count() == 1
    assert "Second" in index.search("LIME", limit=1)[0].chunk.text


def test_ingest_with_smaller_limit_keeps_earlier_papers(tmp_path):
    """Relancer l'ingestion avec moins d'articles ne retire pas ceux déjà ingérés (leurs fiches en dépendent)."""
    from sciforecast.documents.ingest import load_chunks, load_documents

    idx = CountingIndex()
    run_ingest(closed_papers(5), tmp_path, idx)
    stats = run_ingest(closed_papers(2), tmp_path, idx)
    assert stats["papers"] == 2 and idx.encoded == 5
    assert [d.paper_id for d in load_documents(tmp_path)] == ["W1", "W2", "W3", "W4", "W5"]
    assert set(load_chunks(tmp_path)) == {"W1", "W2", "W3", "W4", "W5"}


def test_ingest_stops_when_cancelled(tmp_path):
    from sciforecast.documents.ingest import load_documents

    idx = CountingIndex()
    checks = 0

    def stop_after_two():
        nonlocal checks
        checks += 1
        return checks > 2

    stats = run_ingest(closed_papers(5), tmp_path, idx, should_stop=stop_after_two)
    assert stats.get("cancelled") is True
    assert idx.encoded == 2
    assert [d.paper_id for d in load_documents(tmp_path)] == ["W1", "W2"]


# --- mode « résumé seulement » choisi à la recherche -----------------------------------

def open_papers(n):
    return [make_paper(f"W{i}", access=AccessStatus.FULL_TEXT, rank=i, abstract=f"Abstract number {i} about SHAP.",
                       oa_pdf_urls=[f"https://example.org/{i}.pdf"]) for i in range(1, n + 1)]


def test_abstract_only_downloads_nothing(tmp_path):
    from sciforecast.documents.ingest import load_chunks, load_documents

    calls = []

    def handler(req):
        calls.append(str(req.url))
        return httpx.Response(404)

    papers = open_papers(2) + [make_paper("W9", access=AccessStatus.METADATA_ONLY, rank=9, abstract=None)]
    with http_for(handler) as http:
        from sciforecast.documents.ingest import ingest_session

        stats = ingest_session(papers, tmp_path, tmp_path / "pdf", http, CountingIndex(), 25, 1200, 200,
                               abstract_only=True)
    assert calls == []                                              # aucun PDF demandé, même en accès ouvert
    docs = {d.paper_id: d for d in load_documents(tmp_path)}
    assert docs["W1"].content_level == "abstract" and docs["W1"].retrieval_status == "not_attempted"
    assert docs["W9"].content_level == "none" and stats["mode"] == "résumé seulement"
    assert [c.content_level for c in load_chunks(tmp_path)["W1"]] == ["abstract"]
    assert "W9" not in load_chunks(tmp_path)


def test_abstract_only_keeps_full_text_indexed_by_another_session(tmp_path):
    from sciforecast.documents.ingest import ingest_session

    from sciforecast.documents.models import Chunk

    idx = CountingIndex()
    idx.upsert([Chunk(chunk_id=f"W1:c{n:04d}", paper_id="W1", section="Results", content_level="full_text",
                      text=f"full text part {n} about SHAP") for n in range(1, 4)])
    with http_for(lambda r: httpx.Response(404)) as http:
        ingest_session(open_papers(1), tmp_path, tmp_path / "pdf", http, idx, 25, 1200, 200, abstract_only=True)
    assert idx.count("W1") == 3                                     # texte intégral de l'autre session intact
    assert not idx.search("SHAP", paper_ids=["W1"])
    with http_for(lambda r: httpx.Response(404)) as http:
        ingest_session(open_papers(2)[1:], tmp_path / "b", tmp_path / "pdf", http, idx, 25, 1200, 200,
                       abstract_only=True)
    assert idx.count("W2") == 1                                     # article absent de l'index : résumé indexé
    assert {h.chunk.paper_id for h in idx.search("SHAP")} == {"W2"}


def test_ingest_replaces_cached_full_text_with_abstract(tmp_path):
    from sciforecast.documents.ingest import load_chunks, load_documents
    from sciforecast.documents.models import Chunk, DocumentRecord

    old = DocumentRecord(paper_id="W1", content_level="full_text", retrieval_status="ok", retrieved_at=NOW)
    chunk = Chunk(chunk_id="W1:c0001", paper_id="W1", section="Results",
                  text="Archived text", content_level="full_text")
    (tmp_path / "documents.jsonl").write_text(old.model_dump_json() + "\n", encoding="utf-8")
    (tmp_path / "chunks.jsonl").write_text(chunk.model_dump_json() + "\n", encoding="utf-8")
    papers = open_papers(1)
    run_ingest(papers, tmp_path, CountingIndex())
    assert [d.content_level for d in load_documents(tmp_path)] == ["abstract"]
    assert [c.text for c in load_chunks(tmp_path)["W1"]] == [papers[0].abstract]
