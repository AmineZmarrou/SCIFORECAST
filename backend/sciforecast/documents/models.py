"""Modèles du pipeline documentaire (module 3)."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

ContentLevel = Literal["full_text", "abstract", "none"]


class DocumentRecord(BaseModel):
    """Contenu récupéré pour un article. `content_level` dit ce qui a réellement été analysé (NF04)."""

    paper_id: str
    content_level: ContentLevel
    source_url: str | None = None
    local_path: str | None = None  # PDF conservé en local uniquement, jamais redistribué (NF02)
    sha256: str | None = None
    pages: int | None = None
    retrieval_status: Literal["ok", "failed", "not_attempted"]
    retrieval_error: str | None = None
    retrieved_at: datetime


class Chunk(BaseModel):
    """Fragment indexé. L'identifiant permet de citer précisément la source (F09)."""

    chunk_id: str  # "<paper_id>:c0001"
    paper_id: str
    section: str
    page_start: int | None = None  # 1 = première page ; None pour un résumé
    page_end: int | None = None
    content_level: ContentLevel
    text: str = Field(min_length=1)
