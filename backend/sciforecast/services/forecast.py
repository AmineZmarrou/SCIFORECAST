"""forecast-service : tendances d'une session (module trends/) : profil de sujet déduit d'OpenAlex, part annuelle,
prévision comparée à la baseline, mots-clés.

Lancement : uvicorn sciforecast.services.forecast:create_app --factory --host 0.0.0.0 --port 8091
Accès : OpenAlex (clé OPENALEX_API_KEY seule) ; lit data/corpus, écrit data/trends.
Un calcul à la fois (verrou) : l'orchestrateur n'en lance qu'un de toute façon.
"""

import threading

from fastapi import HTTPException

from ..api.store import SESSION_RE, Store
from ..config import REFERENCE_FICHES_VERSION, Settings, get_settings
from ..connectors.openalex import OpenAlexClient
from ..runner import run_cli
from ..trends.session import compute_session_trends
from .common import make_service


def create_app(settings: Settings | None = None, client_factory=None, step_runner=None):
    settings = settings or get_settings()
    token = settings.internal_token.get_secret_value() if settings.internal_token else None
    app, protected = make_service("forecast", token)
    store = Store(settings.sciforecast_data_dir, REFERENCE_FICHES_VERSION)
    busy = threading.Lock()

    def make_client() -> OpenAlexClient:
        if client_factory:
            return client_factory()
        return OpenAlexClient(
            base_url=settings.openalex_base_url,
            api_key=settings.openalex_api_key.get_secret_value() if settings.openalex_api_key else None,
            mailto=settings.openalex_mailto, timeout_s=settings.openalex_timeout_s,
            max_retries=settings.openalex_max_retries)

    @app.post("/trends/{session_id}", dependencies=protected)
    def trends(session_id: str) -> dict:
        if not SESSION_RE.match(session_id):
            raise HTTPException(422, "identifiant de session invalide")
        session = store.session(session_id)  # 404 si inconnue
        if not busy.acquire(blocking=False):
            raise HTTPException(409, "un calcul de tendances est déjà en cours")
        try:
            code, stderr = compute_session_trends(settings.sciforecast_data_dir, session, make_client,
                                                  step_runner or run_cli)
        finally:
            busy.release()
        return {"code": code, "stderr": stderr[-4000:]}

    return app
