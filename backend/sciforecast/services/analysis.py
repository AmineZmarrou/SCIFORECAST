"""analysis-service : fiches scientifiques par LLM (analysis/), relecture indépendante, vérification des citations.

Lancement : uvicorn sciforecast.services.analysis:create_app --factory --host 0.0.0.0 --port 8094
Accès : Groq (clé LLM), rag-service (recherche de passages) ; lit data/corpus et data/documents, écrit
data/fiches. Ne charge aucun modèle d'embeddings.
"""

import threading

from fastapi import HTTPException
from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints

from ..api.store import SESSION_RE
from ..config import Settings, get_settings
from ..models import MAX_SELECTION, PAPER_ID_PATTERN
from ..runner import run_cli
from .common import make_service


class FichesRequest(BaseModel):
    limit: int = Field(20, ge=1, le=20)
    paper_ids: list[Annotated[str, StringConstraints(pattern=PAPER_ID_PATTERN)]] | None = Field(
        None, max_length=MAX_SELECTION)


def create_app(settings: Settings | None = None, step_runner=None):
    settings = settings or get_settings()
    token = settings.internal_token.get_secret_value() if settings.internal_token else None
    app, protected = make_service("analysis", token)
    busy = threading.Lock()

    @app.post("/fiches/{session_id}", dependencies=protected)
    def fiches(session_id: str, req: FichesRequest) -> dict:
        if not SESSION_RE.match(session_id):
            raise HTTPException(422, "identifiant de session invalide")
        if not busy.acquire(blocking=False):
            raise HTTPException(409, "une génération de fiches est déjà en cours")
        try:
            argv = ["fiches", "--session", session_id, "--limit", str(req.limit)]
            argv += ["--papers", ",".join(req.paper_ids)] if req.paper_ids else []
            code, stderr = (step_runner or run_cli)(argv)
        finally:
            busy.release()
        return {"code": code, "stderr": stderr[-4000:]}

    return app
