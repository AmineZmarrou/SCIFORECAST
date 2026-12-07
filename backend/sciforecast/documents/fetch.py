"""Récupération légale du texte intégral (F03, NF02).

Règles :
- seuls les articles que la source signale en accès ouvert sont téléchargés ;
- seules les URL fournies par OpenAlex (pdf_url, puis oa_url) sont essayées : aucun contournement ;
- le fichier doit être un vrai PDF (signature %PDF) et respecter une taille maximale ;
- en cas d'échec, l'article passe à `retrieval_failed` et l'analyse se replie sur le résumé, signalé comme tel.
"""

import hashlib
import logging
from datetime import datetime, timezone
from pathlib import Path

import httpx

from ..models import AccessStatus, Paper
from .models import DocumentRecord

log = logging.getLogger(__name__)
USER_AGENT = "SciForecast-AI/0.1 (recherche academique; respecte les licences)"


MAX_URLS = 4


def _candidate_urls(p: Paper) -> list[str]:
    urls = [p.pdf_url, *p.oa_pdf_urls, p.oa_url]
    return list(dict.fromkeys(u for u in urls if u))[:MAX_URLS]  # sans doublons, ordre conservé


def _download_pdf(client: httpx.Client, url: str, max_bytes: int) -> bytes:
    with client.stream("GET", url) as resp:
        if resp.status_code != 200:
            raise ValueError(f"HTTP {resp.status_code}")
        declared = resp.headers.get("Content-Length")
        if declared and declared.isdigit() and int(declared) > max_bytes:
            raise ValueError(f"fichier trop gros ({int(declared) // 1_000_000} Mo)")
        buf = bytearray()
        for part in resp.iter_bytes():
            buf.extend(part)
            if len(buf) > max_bytes:
                raise ValueError("fichier trop gros")
    data = bytes(buf)
    if not data.lstrip()[:5].startswith(b"%PDF"):
        ctype = resp.headers.get("Content-Type", "?").split(";")[0]
        raise ValueError(f"pas un PDF ({ctype})")
    return data


def fetch_document(paper: Paper, client: httpx.Client, pdf_dir: Path, max_mb: float) -> DocumentRecord:
    now = datetime.now(timezone.utc)
    abstract_fallback = "abstract" if paper.abstract else "none"

    if paper.access_status is not AccessStatus.FULL_TEXT:
        return DocumentRecord(paper_id=paper.openalex_id, content_level=abstract_fallback,
                              retrieval_status="not_attempted", retrieved_at=now)

    pdf_path = pdf_dir / f"{paper.openalex_id}.pdf"
    if pdf_path.exists() and pdf_path.stat().st_size > 0:
        data = pdf_path.read_bytes()
        return DocumentRecord(paper_id=paper.openalex_id, content_level="full_text", local_path=str(pdf_path),
                              sha256=hashlib.sha256(data).hexdigest(), retrieval_status="ok", retrieved_at=now)

    errors: list[str] = []
    for url in _candidate_urls(paper):
        try:
            data = _download_pdf(client, url, int(max_mb * 1_000_000))
        except (httpx.HTTPError, ValueError) as exc:
            errors.append(f"{url[:80]} : {type(exc).__name__ if isinstance(exc, httpx.HTTPError) else exc}")
            continue
        pdf_dir.mkdir(parents=True, exist_ok=True)
        pdf_path.write_bytes(data)
        return DocumentRecord(paper_id=paper.openalex_id, content_level="full_text", source_url=url,
                              local_path=str(pdf_path), sha256=hashlib.sha256(data).hexdigest(),
                              retrieval_status="ok", retrieved_at=now)

    return DocumentRecord(paper_id=paper.openalex_id, content_level=abstract_fallback, retrieval_status="failed",
                          retrieval_error=" | ".join(errors) or "aucune URL ouverte", retrieved_at=now)


def make_http_client(timeout_s: float) -> httpx.Client:
    return httpx.Client(timeout=timeout_s, follow_redirects=True, headers={"User-Agent": USER_AGENT})
