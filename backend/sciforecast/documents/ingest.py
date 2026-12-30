"""Ingestion d'une session : résumés OpenAlex -> découpage -> index.

Sorties dans data/documents/<session>/ :
- documents.json : niveau de contenu réellement disponible et erreurs, par article ;
- chunks.jsonl   : tous les fragments, avec section, pages et identifiant citable.
"""

import json
import logging
from collections import Counter
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path

import httpx

from ..models import Paper
from .extract import abstract_to_chunks
from .models import Chunk, DocumentRecord

log = logging.getLogger(__name__)


def load_papers(corpus_dir: Path) -> list[Paper]:
    return [Paper(**p) for p in json.loads((corpus_dir / "papers.json").read_text(encoding="utf-8"))]


def process_paper(paper: Paper, http: httpx.Client | None, pdf_dir: Path | None, max_mb: float,
                  size: int, overlap: int, abstract_only: bool = True) -> tuple[DocumentRecord, list[Chunk]]:
    # Les paramètres de téléchargement sont conservés pour les anciens appelants.
    abstract = (paper.abstract or "").strip()
    doc = DocumentRecord(paper_id=paper.openalex_id, content_level="abstract" if abstract else "none",
                         retrieval_status="not_attempted", retrieved_at=datetime.now(timezone.utc))
    return doc, abstract_to_chunks(paper.openalex_id, abstract, size, overlap) if abstract else []


def _read_jsonl(path: Path, model):
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as fh:
        return [model.model_validate_json(line) for line in fh if line.strip()]


def ingest_session(papers: list[Paper], out_dir: Path, pdf_dir: Path | None, http: httpx.Client | None, index,
                   max_mb: float, size: int, overlap: int, force: bool = False,
                   should_stop: Callable[[], bool] | None = None, abstract_only: bool = True) -> dict:
    """Reprenable : chaque article est enregistré dès qu'il est traité (documents.jsonl, chunks.jsonl).
    Un article déjà traité est sauté ; un article dont les fragments sont déjà dans l'index n'est pas
    ré-encodé (l'encodage sur CPU est l'étape lente)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    docs_path, chunks_path = out_dir / "documents.jsonl", out_dir / "chunks.jsonl"
    wanted = {p.openalex_id for p in papers}

    # Les articles ingérés lors d'un lancement précédent restent, même hors de `papers` (limite plus petite) :
    # leurs fiches en dépendent. `force` ne refait que les articles demandés.
    done = {d.paper_id: d for d in _read_jsonl(docs_path, DocumentRecord)
            if not (d.paper_id in wanted and (force or d.content_level == "full_text"))}
    # On ne garde que les fragments d'articles terminés : un arrêt en cours d'article est refait proprement.
    kept_chunks = [c for c in _read_jsonl(chunks_path, Chunk) if c.paper_id in done]
    docs_path.write_text("".join(d.model_dump_json() + "\n" for d in done.values()), encoding="utf-8")
    chunks_path.write_text("".join(c.model_dump_json() + "\n" for c in kept_chunks), encoding="utf-8")

    stopped = False
    reused = kept_other = 0
    with docs_path.open("a", encoding="utf-8") as dfh, chunks_path.open("a", encoding="utf-8") as cfh:
        for i, paper in enumerate(papers, start=1):
            if paper.openalex_id in done:
                continue
            if should_stop and should_stop():
                log.info("Ingestion annulée avant l'article %d/%d (%s)", i, len(papers), paper.openalex_id)
                stopped = True
                break
            doc, chunks = process_paper(paper, http, pdf_dir, max_mb, size, overlap, abstract_only=abstract_only)
            if chunks and index.has_chunks(chunks):
                reused += 1
            elif index.count(paper.openalex_id):
                # L'index est partagé entre sessions : le texte intégral indexé pour une autre session est gardé.
                # Un résumé (1 ou 2 fragments) n'a pas besoin de l'index : il est envoyé en entier au LLM.
                kept_other += 1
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
    if kept_other:
        log.info("Articles dont l'index garde le texte intégral d'une autre session : %d", kept_other)
    result = {
        "papers": len(papers),
        "content_level": dict(Counter(d.content_level for d in docs)),
        "retrieval_status": dict(Counter(d.retrieval_status for d in docs)),
        "chunks": n_chunks,
    }
    result["mode"] = "résumé seulement"
    if stopped:
        result["cancelled"] = True
    return result


def load_documents(out_dir: Path) -> list[DocumentRecord]:
    return _read_jsonl(out_dir / "documents.jsonl", DocumentRecord)


def load_chunks(out_dir: Path) -> dict[str, list[Chunk]]:
    by_paper: dict[str, list[Chunk]] = {}
    with (out_dir / "chunks.jsonl").open(encoding="utf-8") as fh:
        for line in fh:
            c = Chunk.model_validate_json(line)
            by_paper.setdefault(c.paper_id, []).append(c)
    return by_paper
