"""rag-service : ingestion (documents/), index et recherche hybride (index/), embeddings.
Seul service à charger les modèles d'embeddings (fastembed, ~300 Mo de mémoire).

Lancement : uvicorn sciforecast.services.rag:create_app --factory --host 0.0.0.0 --port 8093
Accès : Qdrant, PDF en accès ouvert ; écrit data/documents ; lit data/corpus.
Routes internes : POST /ingest/{session}, POST /search, POST /embed.
"""

import threading

from fastapi import HTTPException
from pydantic import BaseModel, Field

from ..api.store import SESSION_RE
from ..config import Settings, get_settings
from ..runner import run_cli
from .common import make_service

PAPER_RE = r"^W\d{1,12}$"


class IngestRequest(BaseModel):
    limit: int = Field(40, ge=1, le=500)
    force: bool = False


class SearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=2000)
    limit: int = Field(8, ge=1, le=50)
    paper_ids: list[str] | None = Field(None, max_length=500)


class EmbedRequest(BaseModel):
    texts: list[str] = Field(min_length=1, max_length=2000)


def create_app(settings: Settings | None = None, index_factory=None, dense_factory=None, step_runner=None):
    settings = settings or get_settings()
    token = settings.internal_token.get_secret_value() if settings.internal_token else None
    app, protected = make_service("rag", token)
    busy = threading.Lock()
    cache: dict = {}

    def index():
        if "index" not in cache:
            if index_factory:
                cache["index"] = index_factory()
            else:
                from ..index.qdrant_index import open_index

                cache["index"] = open_index(settings.sciforecast_data_dir, settings.embedding_model,
                                            settings.sparse_model, settings.qdrant_url)
        return cache["index"]

    def dense():
        if dense_factory:
            return dense_factory()
        return index().dense  # mêmes modèles que l'index : chargés une seule fois

    @app.post("/ingest/{session_id}", dependencies=protected)
    def ingest(session_id: str, req: IngestRequest) -> dict:
        if not SESSION_RE.match(session_id):
            raise HTTPException(422, "identifiant de session invalide")
        if not busy.acquire(blocking=False):
            raise HTTPException(409, "une ingestion est déjà en cours")
        try:
            argv = ["ingest", "--session", session_id, "--limit", str(req.limit)] + (["--force"] if req.force else [])
            code, stderr = (step_runner or run_cli)(argv)
        finally:
            busy.release()
        return {"code": code, "stderr": stderr[-4000:]}

    @app.post("/search", dependencies=protected)
    def search(req: SearchRequest) -> dict:
        import re

        if req.paper_ids and any(not re.match(PAPER_RE, p) for p in req.paper_ids):
            raise HTTPException(422, "identifiant d'article invalide")
        hits = index().search(req.query, limit=req.limit, paper_ids=req.paper_ids)
        return {"hits": [{"chunk": h.chunk.model_dump(mode="json"), "score": h.score} for h in hits]}

    @app.post("/embed", dependencies=protected)
    def embed(req: EmbedRequest) -> dict:
        return {"vectors": dense().embed_documents(req.texts)}

    return app
