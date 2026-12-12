"""API FastAPI de SciForecast AI (J6). Routes du cahier des charges :

    POST /research-sessions            lancer une collecte (traitement long, asynchrone)
    GET  /research-sessions            lister les sessions
    GET  /research-sessions/{id}       état d'une session (et du traitement en cours)
    POST /jobs/{job_id}/cancel         annuler un traitement
    GET  /sessions/{id}/papers         articles retenus
    GET  /papers/{id}/analysis         fiche scientifique d'un article
    GET  /sessions/{id}/synthesis      synthèse (thèmes, points partagés, divergences)
    GET  /sessions/{id}/forecasts      tendances et prévision
    GET  /sessions/{id}/report         rapport assemblé (JSON)
    GET  /sessions/{id}/report.pdf     rapport final (PDF)

Sécurité (NF01, NF08) :
- si SCIFORECAST_API_TOKEN est défini, toutes les routes sauf /health exigent l'en-tête
  « Authorization: Bearer <jeton> » ; le serveur n'écoute que sur 127.0.0.1 par défaut ;
- entrées validées (filtres de recherche, identifiants) ; aucun chemin de fichier n'est construit à partir
  d'une entrée non validée ;
- aucune clé d'API n'est renvoyée ni journalisée ; les erreurs internes ne renvoient pas de trace.
"""

import hmac
import uuid
from typing import Annotated

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field

from .. import __version__
from ..collect import collect
from ..config import REFERENCE_FICHES_VERSION, Settings, get_settings
from ..connectors.openalex import OpenAlexClient, now_utc
from ..export import export_corpus
from ..models import SearchFilters
from ..report.pdf import build_pdf
from .jobs import Job, JobRunner
from .store import Store, check_session_id

MAX_RESULTS_API = 200  # plafond par session lancée depuis l'API (quotas gratuits)


class SessionRequest(BaseModel):
    filters: SearchFilters
    max_cost_usd: float | None = Field(None, ge=0, le=0.5)


def create_app(settings: Settings | None = None, client_factory=None, wait_jobs: bool = False) -> FastAPI:
    settings = settings or get_settings()
    store = Store(settings.sciforecast_data_dir, REFERENCE_FICHES_VERSION)
    runner = JobRunner()
    app = FastAPI(title="SciForecast AI", version=__version__,
                  description="Recherche scientifique, synthèse et prospective fondées sur les preuves.")
    token = settings.api_token.get_secret_value() if settings.api_token else None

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

    def auth(authorization: Annotated[str | None, Header()] = None) -> None:
        if token is None:
            return
        given = (authorization or "").removeprefix("Bearer ").strip()
        if not hmac.compare_digest(given.encode(), token.encode()):
            raise HTTPException(401, "jeton d'accès manquant ou invalide")

    protected = [Depends(auth)]

    @app.exception_handler(Exception)
    async def internal_error(request: Request, exc: Exception):  # pas de trace ni de secret dans la réponse
        return JSONResponse(status_code=500, content={"detail": "erreur interne"})

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok", "version": __version__, "auth_required": token is not None}

    # --- sessions -----------------------------------------------------------

    @app.post("/research-sessions", status_code=202, dependencies=protected)
    def create_session(req: SessionRequest) -> Job:
        if req.filters.max_results > MAX_RESULTS_API:
            raise HTTPException(422, f"max_results limité à {MAX_RESULTS_API} depuis l'API")
        budget = req.max_cost_usd if req.max_cost_usd is not None else settings.max_cost_usd_per_session
        session_id = now_utc().strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:6]

        def work(should_stop):
            with make_client() as client:
                result = collect(req.filters, client, max_cost_usd=budget, should_stop=should_stop,
                                 session_id=session_id)
            export_corpus(result, settings.sciforecast_data_dir / "corpus")
            errors = list(result.session.errors)
            if settings.database_url is not None:  # base optionnelle : l'export fichiers reste la référence
                try:
                    from ..storage.db import init_db, make_engine, save_collection

                    engine = make_engine(settings.database_url.get_secret_value())
                    init_db(engine)
                    save_collection(engine, result)
                except Exception as exc:  # noqa: BLE001 - l'erreur est rapportée dans le job, sans l'URL
                    errors.append(f"enregistrement en base impossible ({type(exc).__name__}) ; export fichiers fait")
            return result.session.status, errors

        try:
            return runner.submit("collect", session_id, work, wait=wait_jobs)
        except RuntimeError as exc:
            raise HTTPException(409, str(exc))

    @app.get("/research-sessions", dependencies=protected)
    def list_sessions() -> list[dict]:
        return store.sessions()

    @app.get("/research-sessions/{session_id}", dependencies=protected)
    def get_session(session_id: str) -> dict:
        check_session_id(session_id)
        jobs = [j.model_dump(mode="json") for j in runner.all_jobs() if j.session_id == session_id]
        try:
            session = store.session(session_id)
        except HTTPException:
            if not jobs:
                raise
            session = None
        return {"session": session, "jobs": jobs}

    @app.get("/jobs/{job_id}", dependencies=protected)
    def get_job(job_id: str) -> Job:
        job = runner.get(job_id)
        if not job:
            raise HTTPException(404, "traitement introuvable")
        return job

    @app.post("/jobs/{job_id}/cancel", dependencies=protected)
    def cancel_job(job_id: str) -> Job:
        job = runner.cancel(job_id)
        if not job:
            raise HTTPException(404, "traitement introuvable")
        return job

    # --- résultats ---------------------------------------------------------------

    @app.get("/sessions/{session_id}/papers", dependencies=protected)
    def papers(session_id: str, access: str | None = None, limit: int = 100, offset: int = 0) -> dict:
        items = store.papers(session_id)
        if access:
            items = [p for p in items if p["access_status"] == access]
        limit, offset = max(1, min(limit, 500)), max(0, offset)
        fields = ("rank", "openalex_id", "doi", "title", "publication_year", "authors", "venue", "access_status",
                  "license", "is_retracted", "landing_page_url", "cited_by_count")
        return {"total": len(items), "offset": offset, "limit": limit,
                "items": [{k: p.get(k) for k in fields} for p in items[offset:offset + limit]]}

    @app.get("/papers/{paper_id}/analysis", dependencies=protected)
    def analysis(paper_id: str, session_id: str | None = None) -> dict:
        session_id, paper = store.find_paper(paper_id, session_id)
        fiche = store.fiche(session_id, paper_id)
        return {"session_id": session_id, "paper": {k: paper.get(k) for k in ("openalex_id", "doi", "title",
                "publication_year", "access_status", "landing_page_url")},
                "fiches_version": store.fiches_version if fiche else None, "fiche": fiche,
                "status": "disponible" if fiche else "aucune fiche générée pour cet article"}

    @app.get("/sessions/{session_id}/synthesis", dependencies=protected)
    def synthesis(session_id: str) -> dict:
        return {"synthesis": store.synthesis(session_id), "coverage": store.coverage(session_id)}

    @app.get("/sessions/{session_id}/forecasts", dependencies=protected)
    def forecasts(session_id: str) -> dict:
        session = store.session(session_id)
        t = store.trends()
        return {"session_query": session["filters"]["query"], "trend_query": t["series"]["query"],
                "same_query": session["filters"]["query"] == t["series"]["query"],
                "chosen_model": t["chosen_model"], "chosen_reason": t["chosen_reason"], "scores": t["scores"],
                "forecast": t["forecast"], "baseline_forecast": t["baseline_forecast"],
                "series": t["series"]["points"], "notes": t["series"]["notes"], "keywords": store.keywords()}

    @app.get("/sessions/{session_id}/report", dependencies=protected)
    def report(session_id: str) -> dict:
        session = store.session(session_id)
        part = {}
        for name, fn in (("synthesis", lambda: store.synthesis(session_id)), ("forecasts", lambda: forecasts(session_id))):
            try:
                part[name] = fn()
            except HTTPException as exc:
                part[name] = {"available": False, "reason": exc.detail}
        papers_ = store.papers(session_id)
        return {"generated_at": now_utc().isoformat(), "parameters": session["filters"],
                "source": session["source"], "request_filter": session["request_filter"],
                "collected_at": session["started_at"], "stats": session["stats"], "errors": session["errors"],
                "bibliography": [{k: p.get(k) for k in ("openalex_id", "doi", "title", "authors", "publication_year",
                                                        "venue", "landing_page_url")} for p in papers_],
                **part}

    @app.get("/sessions/{session_id}/report.pdf", dependencies=protected, response_class=Response)
    def report_pdf(session_id: str) -> Response:
        check_session_id(session_id)
        try:
            pdf = build_pdf(settings.sciforecast_data_dir, session_id, REFERENCE_FICHES_VERSION)
        except FileNotFoundError:
            raise HTTPException(404, "session introuvable")
        return Response(pdf, media_type="application/pdf", headers={
            "Content-Disposition": f'attachment; filename="rapport-{session_id}.pdf"',
            "Cache-Control": "no-store"})

    return app


def check_exposure(s: Settings) -> None:
    """Sécurisé par défaut (NF01) : refuse d'écouter hors de la machine locale sans jeton d'accès."""
    if s.api_host not in ("127.0.0.1", "localhost", "::1") and s.api_token is None:
        raise SystemExit(f"Refus de démarrer : écoute sur {s.api_host} sans SCIFORECAST_API_TOKEN. "
                         "Définissez un jeton ou écoutez sur 127.0.0.1.")


def main() -> None:
    import uvicorn

    s = get_settings()
    check_exposure(s)
    uvicorn.run(create_app(s), host=s.api_host, port=s.api_port, log_level="info")


if __name__ == "__main__":
    main()
