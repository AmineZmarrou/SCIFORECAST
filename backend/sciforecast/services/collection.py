"""collection-service : collecte d'une session sur OpenAlex (collect.py, connectors/), export des fichiers,
enregistrement en base.

Lancement : uvicorn sciforecast.services.collection:create_app --factory --host 0.0.0.0 --port 8092
Accès : OpenAlex (clé seule), PostgreSQL ; écrit data/corpus et le cache OpenAlex.
Annulation : le service lit `cancel_requested` du traitement dans la table api_jobs, que l'orchestrateur met à
jour ; elle fonctionne donc quelle que soit l'instance de l'orchestrateur qui reçoit la demande.
"""

import re
import threading
from functools import lru_cache
from typing import Annotated

from fastapi import HTTPException, Query
from pydantic import BaseModel, Field

from ..api.store import SESSION_RE
from ..config import Settings, get_settings
from ..connectors.openalex import OpenAlexClient, OpenAlexError
from ..connectors.suggest import suggest
from ..collection_run import run_collection
from ..models import SearchFilters
from .common import make_service

JOB_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")


class CollectRequest(BaseModel):
    session_id: str = Field(pattern=SESSION_RE.pattern)
    job_id: str | None = Field(None, pattern=JOB_RE.pattern)
    filters: SearchFilters
    max_cost_usd: float = Field(ge=0, le=0.5)


def create_app(settings: Settings | None = None, client_factory=None, cancel_reader=None):
    settings = settings or get_settings()
    token = settings.internal_token.get_secret_value() if settings.internal_token else None
    app, protected = make_service("collection", token)
    db_url = settings.database_url.get_secret_value() if settings.database_url else None
    busy = threading.Lock()
    engine = None
    if db_url and cancel_reader is None:
        from ..storage.db import make_engine

        engine = make_engine(db_url)

    def make_client() -> OpenAlexClient:
        if client_factory:
            return client_factory()
        return OpenAlexClient(
            base_url=settings.openalex_base_url,
            api_key=settings.openalex_api_key.get_secret_value() if settings.openalex_api_key else None,
            mailto=settings.openalex_mailto, timeout_s=settings.openalex_timeout_s,
            max_retries=settings.openalex_max_retries,
            cache_dir=settings.sciforecast_data_dir / "cache" / "openalex",
            cache_ttl_hours=settings.openalex_cache_ttl_hours)

    def cancelled(job_id: str | None) -> bool:
        if job_id is None:
            return False
        if cancel_reader is not None:
            return cancel_reader(job_id)
        if engine is None:
            return False
        from sqlalchemy import text

        try:
            with engine.connect() as c:
                return bool(c.execute(text("SELECT cancel_requested FROM api_jobs WHERE id = :i"),
                                      {"i": job_id}).scalar())
        except Exception:  # noqa: BLE001 - table absente ou base injoignable : pas d'annulation
            return False

    def make_suggest_client() -> OpenAlexClient:
        if client_factory:
            return client_factory()
        # Pendant la saisie : délai court et une seule nouvelle tentative (certains appels restent sans réponse).
        return OpenAlexClient(
            base_url=settings.openalex_base_url,
            api_key=settings.openalex_api_key.get_secret_value() if settings.openalex_api_key else None,
            mailto=settings.openalex_mailto, timeout_s=3.0, max_retries=1)

    shared: dict = {}  # un seul client : la connexion à OpenAlex est réutilisée d'une saisie à l'autre

    @lru_cache(maxsize=500)  # les échecs ne sont pas mis en cache (exception)
    def cached_suggest(q: str) -> tuple:
        if "client" not in shared:
            shared["client"] = make_suggest_client()
        return tuple(suggest(shared["client"], q))

    @app.get("/suggest", dependencies=protected)
    def suggest_route(q: Annotated[str, Query(min_length=3, max_length=80)]) -> dict:
        try:
            return {"suggestions": list(cached_suggest(q.lower()))}
        except OpenAlexError:  # suggestions facultatives : une panne d'OpenAlex ne doit pas ouvrir de disjoncteur
            return {"suggestions": []}

    @app.post("/collect", dependencies=protected)
    def collect_route(req: CollectRequest) -> dict:
        if not busy.acquire(blocking=False):
            raise HTTPException(409, "une collecte est déjà en cours")
        try:
            status, errors = run_collection(req.filters, req.session_id, req.max_cost_usd,
                                            settings.sciforecast_data_dir, make_client, db_url,
                                            lambda: cancelled(req.job_id))
        finally:
            busy.release()
        return {"status": status, "errors": errors}

    return app
