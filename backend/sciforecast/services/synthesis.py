"""synthesis-service : thèmes, points partagés, divergences et relecture (synthesis/).

Lancement : uvicorn sciforecast.services.synthesis:create_app --factory --host 0.0.0.0 --port 8095
Accès : Groq (clé LLM), rag-service (embeddings pour les doublons) ; lit data/fiches et data/topics, écrit
data/synthesis. Le profil de sujet est lu dans data/topics/<session>.json (écrit par l'orchestrateur) : aucun
chemin de fichier ne vient de la requête.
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


class SynthesisRequest(BaseModel):
    fiches_version: str = Field(pattern=r"^fiche-v\d+$")
    paper_ids: list[Annotated[str, StringConstraints(pattern=PAPER_ID_PATTERN)]] | None = Field(
        None, min_length=2, max_length=MAX_SELECTION)


def create_app(settings: Settings | None = None, step_runner=None):
    settings = settings or get_settings()
    token = settings.internal_token.get_secret_value() if settings.internal_token else None
    app, protected = make_service("synthesis", token)
    busy = threading.Lock()

    @app.post("/synthesis/{session_id}", dependencies=protected)
    def synthesis(session_id: str, req: SynthesisRequest) -> dict:
        if not SESSION_RE.match(session_id):
            raise HTTPException(422, "identifiant de session invalide")
        argv = ["synthesis", "--session", session_id, "--fiches", req.fiches_version]
        argv += ["--papers", ",".join(req.paper_ids)] if req.paper_ids else []
        profile = settings.sciforecast_data_dir / "topics" / f"{session_id}.json"
        if profile.is_file():
            argv += ["--topic", str(profile)]
        if not busy.acquire(blocking=False):
            raise HTTPException(409, "une synthèse est déjà en cours")
        try:
            code, stderr = (step_runner or run_cli)(argv)
        finally:
            busy.release()
        return {"code": code, "stderr": stderr[-4000:]}

    return app

