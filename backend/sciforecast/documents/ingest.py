"""Ingestion d'une session : récupération -> extraction -> découpage -> index.

Sorties dans data/documents/<session>/ :
- documents.json : niveau de contenu réellement disponible et erreurs, par article ;
- chunks.jsonl   : tous les fragments, avec section, pages et identifiant citable.
"""

import json
import logging
from collections import Counter
from pathlib import Path

import httpx
import pymupdf

from ..models import Paper
from .extract import abstract_to_chunks, blocks_to_chunks, pdf_to_blocks
from .fetch import fetch_document
from .models import Chunk, DocumentRecord

log = logging.getLogger(__name__)
MIN_FULLTEXT_CHARS = 2000  # en dessous, le PDF est probablement scanné ou vide : repli sur le résumé


def load_papers(corpus_dir: Path) -> list[Paper]:
    return [Paper(**p) for p in json.loads((corpus_dir / "papers.json").read_text(encoding="utf-8"))]


def process_paper(paper: Paper, http: httpx.Client, pdf_dir: Path, max_mb: float,
                  size: int, overlap: int) -> tuple[DocumentRecord, list[Chunk]]:
    doc = fetch_document(paper, http, pdf_dir, max_mb)
    chunks: list[Chunk] = []
    if doc.content_level == "full_text" and doc.local_path:
        try:
            blocks, n_pages = pdf_to_blocks(doc.local_path)
            doc.pages = n_pages
            if sum(len(b.text) for b in blocks) >= MIN_FULLTEXT_CHARS:
                chunks = blocks_to_chunks(paper.openalex_id, blocks, "full_text", size, overlap)
            else:
                doc.retrieval_error = "texte extrait insuffisant (PDF scanné ou vide)"
        except (pymupdf.FileDataError, RuntimeError, ValueError) as exc:
            doc.retrieval_error = f"extraction impossible : {exc}"
        if not chunks:
            doc.retrieval_status = "failed"
            doc.content_level = "abstract" if paper.abstract else "none"
    if not chunks and paper.abstract:
        chunks = abstract_to_chunks(paper.openalex_id, paper.abstract, size, overlap)
    return doc, chunks


def _read_jsonl(path: Path, model):
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as fh:
        return [model.model_validate_json(line) for line in fh if line.strip()]


def ingest_session(papers: list[Paper], out_dir: Path, pdf_dir: Path, http: httpx.Client, index,
                   max_mb: float, size: int, overlap: int, force: bool = False) -> dict:
    """Reprenable : chaque article est enregistré dès qu'il est traité (documents.jsonl, chunks.jsonl).
    Un article déjà traité est sauté ; un article dont les fragments sont déjà dans l'index n'est pas
    ré-encodé (l'encodage sur CPU est l'étape lente)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    docs_path, chunks_path = out_dir / "documents.jsonl", out_dir / "chunks.jsonl"
    wanted = {p.openalex_id for p in papers}

    # Les articles ingérés lors d'un lancement précédent restent, même hors de `papers` (limite plus petite) :
    # leurs fiches en dépendent. `force` ne refait que les articles demandés.
    done = {d.paper_id: d for d in _read_jsonl(docs_path, DocumentRecord)
            if not (force and d.paper_id in wanted)}
    # On ne garde que les fragments d'articles terminés : un arrêt en cours d'article est refait proprement.
    kept_chunks = [c for c in _read_jsonl(chunks_path, Chunk) if c.paper_id in done]
    docs_path.write_text("".join(d.model_dump_json() + "\n" for d in done.values()), encoding="utf-8")
    chunks_path.write_text("".join(c.model_dump_json() + "\n" for c in kept_chunks), encoding="utf-8")

    reused = 0
    with docs_path.open("a", encoding="utf-8") as dfh, chunks_path.open("a", encoding="utf-8") as cfh:
        for i, paper in enumerate(papers, start=1):
            if paper.openalex_id in done:
                continue
            doc, chunks = process_paper(paper, http, pdf_dir, max_mb, size, overlap)
            if chunks and index.has_chunks(chunks):
                reused += 1
            else:
                index.delete_paper(paper.openalex_id)
                if chunks:
                    index.upsert(chunks)
            cfh.writelines(c.model_dump_json() + "\n" for c in chunks)
            cfh.flush()
            dfh.write(doc.model_dump_json() + "\n")  # écrit en dernier : marque l'article comme terminé
            dfh.flush()
            done[paper.openalex_id] = doc
            log.info("[%d/%d] %s : %s, %d fragments", i, len(papers), paper.openalex_id, doc.content_level, len(chunks))

    docs = [done[p.openalex_id] for p in papers if p.openalex_id in done]
    n_chunks = sum(1 for _ in _read_jsonl(chunks_path, Chunk))
    log.info("Articles dont l'index était déjà à jour : %d", reused)
    return {
        "papers": len(papers),
        "content_level": dict(Counter(d.content_level for d in docs)),
        "retrieval_status": dict(Counter(d.retrieval_status for d in docs)),
        "chunks": n_chunks,
    }


def load_documents(out_dir: Path) -> list[DocumentRecord]:
    return _read_jsonl(out_dir / "documents.jsonl", DocumentRecord)


def load_chunks(out_dir: Path) -> dict[str, list[Chunk]]:
    by_paper: dict[str, list[Chunk]] = {}
    with (out_dir / "chunks.jsonl").open(encoding="utf-8") as fh:
        for line in fh:
            c = Chunk.model_validate_json(line)
            by_paper.setdefault(c.paper_id, []).append(c)
    return by_paper
