"""API FastAPI de SciForecast AI (J6). Routes du cahier des charges :

    POST /research-sessions            lancer une collecte (traitement long, asynchrone)
    GET  /research-sessions            lister les sessions
    GET  /research-sessions/{id}       état d'une session (et du traitement en cours)
    POST /jobs/{job_id}/cancel         annuler un traitement
    GET  /sessions/{id}/papers         articles retenus
    GET  /sessions/{id}/selection-check  mots-clés communs aux articles choisis pour la synthèse
    GET  /papers/{id}/analysis         fiche scientifique d'un article
    GET  /sessions/{id}/synthesis      synthèse (thèmes, points partagés, divergences)
    GET  /sessions/{id}/forecasts      tendances et prévision
    GET  /sessions/{id}/report         rapport assemblé (JSON)
    GET  /sessions/{id}/report.pdf     rapport final (PDF)
    POST /sessions/{id}/pipeline       ingestion, fiches, synthèse (asynchrone ; sessions auditées figées)

Sécurité (NF01, NF08) :
- connexion par compte ou jeton administrateur pour les scripts.
- entrées validées (filtres de recherche, identifiants) ; aucun chemin de fichier n'est construit à partir
  d'une entrée non validée ;
- aucune clé d'API n'est renvoyée ni journalisée ; les erreurs internes ne renvoient pas de trace.
"""

import contextlib
import json
import re
import uuid
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field, StringConstraints

from .. import __version__
from ..analysis.fiche import PROMPT_VERSION
from ..config import PILOT_SESSION_ID, REFERENCE_FICHES_VERSION, Settings, get_settings
from ..connectors.openalex import OpenAlexClient, OpenAlexError, now_utc
from ..connectors.suggest import suggest
from ..models import MAX_SELECTION, PAPER_ID_PATTERN, SearchFilters, session_expression
from ..report.pdf import build_pdf
from .auth import User, admin, current_user, install_auth
from .jobs import Job, JobRunner
from .store import Store, check_session_id

MAX_RESULTS_API = 500  # articles valides par session lancée depuis l'API (les fiches restent à 20 par lot)


class SessionRequest(BaseModel):
    filters: SearchFilters
    max_cost_usd: float | None = Field(None, ge=0, le=0.5)


Step = Literal["ingest", "fiches", "synthesis", "trends"]
STEP_ORDER: tuple[Step, ...] = ("ingest", "fiches", "synthesis", "trends")
STEP_LABELS = {"ingest": "extraction et indexation des résumés", "fiches": "fiches scientifiques",
               "synthesis": "synthèse", "trends": "tendances et mots-clés"}


class PipelineRequest(BaseModel):
    steps: list[Step] = Field(min_length=1, max_length=4)
    ingest_limit: int = Field(40, ge=1, le=MAX_RESULTS_API)  # articles téléchargés, par rang
    fiches_limit: int = Field(20, ge=1, le=20)                # fiches générées (quotas LLM gratuits)
    # Sélection de l'utilisateur (synthèse d'articles choisis) : ingestion, fiches et synthèse de ces seuls articles.
    paper_ids: list[Annotated[str, StringConstraints(pattern=PAPER_ID_PATTERN)]] | None = Field(
        None, min_length=2, max_length=MAX_SELECTION)


def write_session_profile(data_dir, session: dict):
    """Profil de sujet d'une session lancée depuis l'API : le domaine est la requête elle-même (sans
    guillemets). Seuls les prompts de synthèse s'en servent ; les tendances restent celles du pilote."""
    import json
    import re

    from ..topics import TopicProfile

    query = session["filters"]["query"]
    domain = re.sub(r"\s+", " ", query.replace('"', "")).strip()[:80]
    domain = domain if len(domain) >= 2 else "the topic"
    query = query if len(query.strip()) >= 2 else domain
    profile = TopicProfile(slug="s-" + session["id"].lower(), query=query, domain_en=domain, domain_fr=domain,
                           reference_subfield="1702")
    path = data_dir / "topics" / f"{session['id']}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(profile.model_dump_json(indent=1), encoding="utf-8")
    return path


_SECRET_RE = re.compile(r"(gsk_|sk-)[A-Za-z0-9_\-]{8,}|Bearer\s+\S+|api_key=[^&\s]+", re.IGNORECASE)
_CAUSES = [  # (motif dans les messages d'erreur, explication affichée dans l'interface)
    (re.compile(r"service « [a-z]+ » indisponible", re.I),
     "un service interne est indisponible (docker compose ps) ; relancez dans quelques instants"),
    (re.compile(r"HTTP 403.*(Access denied|network settings)", re.I | re.S),
     "Groq refuse l'accès depuis ce réseau : coupez le VPN ou le proxy, puis relancez"),
    (re.compile(r"HTTP 401|invalid api key|invalid_api_key", re.I),
     "clé Groq refusée : vérifiez GROQ_API_KEY dans .env"),
    (re.compile(r"HTTP 413|Request too large", re.I),
     "demande trop longue pour la limite gratuite de Groq (8 000 tokens par minute) : relancez la synthèse "
     "après la mise à jour, qui découpe les demandes ; sinon réduisez le nombre de fiches"),
    (re.compile(r"HTTP 429|rate limit|quota", re.I),
     "quota gratuit de Groq atteint : réessayez plus tard"),
    (re.compile(r"Lancez d'abord", re.I), "étape précédente manquante : lancez d'abord l'ingestion"),
    (re.compile(r"Aucune nouvelle fiche possible[^\n]*", re.I), None),  # message déjà lisible : affiché tel quel
    (re.compile(r"ConnectError|ConnectTimeout|Name or service not known|getaddrinfo", re.I),
     "service externe injoignable : vérifiez la connexion Internet"),
]


def _choice_reason(t: dict) -> str:
    """Raison du modèle retenu, recalculée pour les fichiers écrits avant la distinction « aucun test possible »."""
    if t.get("policy") or "cutoffs" not in t or t["cutoffs"] or t.get("chosen_model") is None:  # None : aucune prévision
        return t["chosen_reason"]
    from ..trends.models import choice_reason

    return choice_reason(t["chosen_model"], False, t.get("model_years"), [])


def _filter_declining(kw: dict | None) -> dict | None:
    """Même seuil que trends.keywords.declining, appliqué aussi aux fichiers calculés avant ce seuil."""
    from ..trends.keywords import MIN_DECLINE_COUNT

    for part in (kw or {}).values():
        if isinstance(part, dict) and isinstance(part.get("declining"), list):
            part["declining"] = [t for t in part["declining"] if (t.get("start_count") or 0) >= MIN_DECLINE_COUNT]
    return kw


MAX_SHARED_KEYWORDS = 200


def _paper_keywords(p: dict) -> dict[str, str]:
    """Mots-clés OpenAlex d'un article : forme comparée (casse et espaces ignorés) -> forme affichée."""
    names = (" ".join(str(k).split()) for k in p.get("keywords") or [])
    return {n.casefold(): n for n in names if n}


def _shared_keywords(papers: list[dict]) -> list[dict]:
    """Mots-clés OpenAlex présents dans au moins deux articles, les plus fréquents d'abord."""
    counts: dict[str, int] = {}
    shown: dict[str, str] = {}
    for p in papers:
        for key, name in _paper_keywords(p).items():
            counts[key] = counts.get(key, 0) + 1
            shown.setdefault(key, name)
    ranked = sorted((k for k, n in counts.items() if n >= 2), key=lambda k: (-counts[k], k))
    return [{"keyword": shown[k], "count": counts[k]} for k in ranked[:MAX_SHARED_KEYWORDS]]


def _claim_kinds(fiche: dict | None) -> list[str]:
    """Types des affirmations d'une fiche (un champ contient une affirmation ou une liste d'affirmations)."""
    kinds = []
    for value in ((fiche or {}).get("content") or {}).values():
        for c in value if isinstance(value, list) else [value]:
            if isinstance(c, dict) and c.get("kind"):
                kinds.append(str(c["kind"]))
    return kinds


BROAD_KEYWORD_SHARE = 0.25  # mot-clé présent dans plus d'un quart des articles de la session : trop général
BROAD_MIN_SESSION = 8


def selection_check(papers: list[dict], session_papers: list[dict] | None = None,
                    claim_kinds: dict[str, list[str]] | None = None) -> dict:
    """Indication, avant la synthèse, que les articles choisis traitent d'une même question : un thème de synthèse
    exige au moins deux articles. Repère les articles qui ne partagent aucun mot-clé OpenAlex avec les autres.
    verdict : « related » (chaque article partage un mot-clé avec un autre), « partial » (certains n'en partagent
    aucun), « broad » (seuls des mots-clés très répandus dans la session sont partagés, par exemple « large language
    models » pour 12 articles sur 40 : lien trop général), « unrelated » (aucun mot-clé commun), « unknown » (moins de
    deux articles ont des mots-clés). `claim_kinds` : types des affirmations de la fiche de chaque article ; un article
    dont la fiche ne contient que des descriptions (une revue, le plus souvent) est signalé dans `descriptive`."""
    brief = lambda p: {"openalex_id": p["openalex_id"], "title": p.get("title") or ""}  # noqa: E731
    known = [p for p in papers if _paper_keywords(p)]
    shared = _shared_keywords(known)
    session_papers = session_papers or []
    in_session = {k["keyword"].casefold(): k["count"] for k in _shared_keywords(session_papers)}
    broad_at = BROAD_KEYWORD_SHARE * len(session_papers)
    for k in shared:
        k["session_count"] = in_session.get(k["keyword"].casefold(), k["count"])
        k["broad"] = len(session_papers) >= BROAD_MIN_SESSION and k["session_count"] > broad_at
    common = {k["keyword"].casefold() for k in shared}
    isolated = [brief(p) for p in known if not common & set(_paper_keywords(p))]
    if len(known) < 2:
        verdict = "unknown"
    elif not shared:
        verdict = "unrelated"
    elif isolated:
        verdict = "partial"
    else:
        verdict = "broad" if all(k["broad"] for k in shared) else "related"
    descriptive = [brief(p) for p in papers
                   if (claim_kinds or {}).get(p["openalex_id"])
                   and all(k == "description" for k in claim_kinds[p["openalex_id"]])]
    return {"verdict": verdict, "total": len(papers), "checked": len(known), "shared": shared,
            "isolated": isolated if shared else [], "unchecked": [brief(p) for p in papers if not _paper_keywords(p)],
            "session_total": len(session_papers), "descriptive": descriptive,
            "with_fiche": sum(1 for p in papers if (claim_kinds or {}).get(p["openalex_id"]))}


def explain_failure(stderr: str) -> str:
    """Cause lisible d'un échec, d'après les messages d'erreur de l'étape (sans secret)."""
    text = _SECRET_RE.sub("***", stderr)
    for pattern, cause in _CAUSES:
        m = pattern.search(text)
        if m:
            return cause or m.group(0)[:400]
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    return lines[-1][:200] if lines else "voir le journal du serveur"


def default_step_runner(argv: list[str]) -> tuple[int, str]:
    """Lance une commande de la CLI ; renvoie (code, messages d'erreur)."""
    from ..runner import run_cli

    return run_cli(argv)


def create_app(settings: Settings | None = None, client_factory=None, wait_jobs: bool = False,
               step_runner=None, job_runner=None, service_transport=None) -> FastAPI:
    settings = settings or get_settings()
    store = Store(settings.sciforecast_data_dir, REFERENCE_FICHES_VERSION)
    if job_runner is not None:
        runner = job_runner
    elif settings.database_url is not None:
        # Plusieurs instances possibles : état et verrou « un traitement à la fois » partagés dans PostgreSQL.
        from ..storage.db import make_engine
        from .pg_jobs import PgJobRunner

        runner = PgJobRunner(make_engine(settings.database_url.get_secret_value()),
                             import_dir=settings.sciforecast_data_dir / "jobs")
    else:
        runner = JobRunner(settings.sciforecast_data_dir / "jobs")  # une instance : état sur disque
    clients: list = []  # clients des services internes, fermés à l'arrêt

    @contextlib.asynccontextmanager
    async def lifespan(_app):
        yield
        app.state.auth_engine.dispose()
        for cl in clients:
            await cl.aclose()

    app = FastAPI(title="SciForecast AI", version=__version__, lifespan=lifespan,
                  description="Recherche scientifique, synthèse et prospective fondées sur les preuves.")
    from ..observability import install_observability
    from ..services.broker import EventBroker

    install_observability(app, "orchestrator")
    broker = EventBroker(settings.broker_url, settings.broker_user, settings.broker_password,
                         service_name="orchestrator")
    install_auth(app, settings)
    internal_token = settings.internal_token.get_secret_value() if settings.internal_token else None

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

    protected = [Depends(current_user)]
    restricted = [Depends(admin)]

    from fastapi.exception_handlers import request_validation_exception_handler
    from fastapi.exceptions import RequestValidationError

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        if request.url.path.startswith("/auth/"):
            message = "Vérifiez l’adresse e-mail et le mot de passe (12 à 256 caractères)."
            if request.url.path.endswith("/profile"):
                message = "Le prénom et le nom sont limités à 80 caractères chacun."
            elif request.url.path.endswith("/confirm"):
                message = "Vérifiez le code à 8 chiffres et les champs du formulaire."
            elif request.url.path.endswith("/reset/request"):
                message = "Vérifiez votre adresse e-mail."
            return JSONResponse(status_code=422, content={"detail": message})
        return await request_validation_exception_handler(request, exc)

    @app.exception_handler(Exception)
    async def internal_error(request: Request, exc: Exception):  # pas de trace ni de secret dans la réponse
        return JSONResponse(status_code=500, content={"detail": "erreur interne"})

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok", "version": __version__, "auth_required": True}

    # --- sessions -----------------------------------------------------------

    @app.post("/research-sessions", status_code=202, dependencies=restricted)
    def create_session(req: SessionRequest) -> Job:
        if req.filters.max_results > MAX_RESULTS_API:
            raise HTTPException(422, f"max_results limité à {MAX_RESULTS_API} depuis l'API")
        budget = req.max_cost_usd if req.max_cost_usd is not None else settings.max_cost_usd_per_session
        session_id = now_utc().strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:6]

        def work(control):
            if settings.collection_service_url:  # collection-service ; l'annulation est lue dans api_jobs
                broker.publish("job.started", {"job_type": "collect", "session_id": session_id})
                try:
                    r = call_from_thread("collection", settings.collection_service_url, internal_token,
                                         collection_breaker, "POST", "/collect", transport=service_transport,
                                         timeout_s=settings.service_step_timeout_s,
                                         json={"session_id": session_id, "job_id": getattr(control, "job_id", None),
                                               "filters": req.filters.model_dump(mode="json"),
                                               "max_cost_usd": budget})
                except ServiceUnavailable as exc:
                    broker.publish("job.failed", {"job_type": "collect", "session_id": session_id, "error": str(exc)})
                    return "failed", [str(exc)]
                if r.status_code != 200:
                    broker.publish("job.failed", {"job_type": "collect", "session_id": session_id,
                                                  "error": f"HTTP {r.status_code}"})
                    return "failed", [f"service « collection » : HTTP {r.status_code} {r.text[:200]}"]
                body = r.json()
                broker.publish(f"job.{body['status']}", {"job_type": "collect", "session_id": session_id})
                return body["status"], list(body.get("errors") or [])
            from ..collection_run import run_collection

            return run_collection(req.filters, session_id, budget, settings.sciforecast_data_dir, make_client,
                                  settings.database_url.get_secret_value() if settings.database_url else None,
                                  control)

        try:
            return runner.submit("collect", session_id, work, wait=wait_jobs)
        except RuntimeError as exc:
            raise HTTPException(409, str(exc))

    @app.get("/research-sessions/{session_id}/progress", dependencies=restricted)
    def collection_progress(session_id: str) -> dict:
        """Compteurs de la collecte en cours ou terminée ; vide si aucun (ancienne session)."""
        path = settings.sciforecast_data_dir / "corpus" / check_session_id(session_id) / "progress.json"
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    @app.get("/sessions/{session_id}/pipeline/progress", dependencies=restricted)
    def pipeline_progress(session_id: str) -> dict:
        """Avancement des étapes longues (fiches, synthèse) d'après les fichiers écrits par les services."""
        from .. import progress

        sid = check_session_id(session_id)
        root = settings.sciforecast_data_dir
        return {step: progress.read(root / step / sid / progress.FILE) for step in ("fiches", "synthesis")}

    run_step = step_runner or default_step_runner

    @app.post("/sessions/{session_id}/pipeline", status_code=202, dependencies=restricted)
    def pipeline(session_id: str, req: PipelineRequest) -> Job:
        """Ingestion, fiches et synthèse d'une session, dans l'ordre, en un traitement annulable entre étapes.

        Les sessions dont les résultats ont été audités (pilote, fiches de référence) sont figées : refus 409.
        """
        store.session(session_id)  # 422 si identifiant invalide, 404 si session inconnue
        if session_id == PILOT_SESSION_ID or (
                settings.sciforecast_data_dir / "fiches" / session_id / REFERENCE_FICHES_VERSION).is_dir():
            raise HTTPException(409, "session figée : ses résultats ont été audités et ne sont pas recalculés")
        steps = [s for s in STEP_ORDER if s in req.steps]
        # Clé LLM nécessaire ici seulement si l'étape est faite dans l'orchestrateur (pas de service configuré).
        local_llm = {s for s in ("fiches", "synthesis") if s in steps and not
                     (settings.analysis_service_url if s == "fiches" else settings.synthesis_service_url)}
        if local_llm and (settings.llm_api_key is None or not settings.llm_critic_model):
            raise HTTPException(422, "fiches et synthèse demandent GROQ_API_KEY et un modèle relecteur dans .env")
        selected = list(dict.fromkeys(req.paper_ids)) if req.paper_ids else None
        if selected:
            unknown = sorted(set(selected) - {p["openalex_id"] for p in store.papers(session_id)})
            if unknown:
                raise HTTPException(422, f"articles absents de la session : {', '.join(unknown[:5])}")
            if len(selected) < 2:
                raise HTTPException(422, "une synthèse demande au moins 2 articles distincts")
        fiches_limit = min(len(selected), 20) if selected else req.fiches_limit  # une fiche par article choisi
        # La synthèse décrit le sujet au LLM : profil tiré de la requête de la session, et non le pilote XAI.
        profile_path = write_session_profile(settings.sciforecast_data_dir, store.session(session_id))
        only = ["--papers", ",".join(selected)] if selected else []
        argv = {"ingest": ["ingest", "--session", session_id, "--limit", str(req.ingest_limit), *only],
                "fiches": ["fiches", "--session", session_id, "--limit", str(fiches_limit), *only],
                "synthesis": ["synthesis", "--session", session_id, "--fiches", PROMPT_VERSION,
                              "--topic", str(profile_path), *only]}
        extra = {"paper_ids": selected} if selected else {}

        session = store.session(session_id)

        def run_trends():
            """Profil déduit d'OpenAlex, puis séries et mots-clés : forecast-service s'il est configuré, sinon
            le module directement (monolithe)."""
            if settings.forecast_service_url:
                return call_service(forecast_breaker, "forecast", settings.forecast_service_url,
                                    f"/trends/{session_id}")
            from ..trends.session import compute_session_trends

            return compute_session_trends(settings.sciforecast_data_dir, session, make_client, run_step)

        def work(control):
            for n, step in enumerate(steps, start=1):
                if control():
                    broker.publish("job.cancelled", {"job_type": "pipeline", "session_id": session_id, "step": step})
                    return "cancelled", [f"annulé avant l'étape {step}"]
                control.progress(f"{n}/{len(steps)} {STEP_LABELS[step]} : en cours")
                broker.publish("step.started", {"session_id": session_id, "step": step, "index": n, "total": len(steps)})
                try:
                    if step == "trends":
                        res = run_trends()
                    elif step == "ingest" and settings.rag_service_url:  # rag-service
                        res = call_service(rag_breaker, "rag", settings.rag_service_url, f"/ingest/{session_id}",
                                           json={"limit": req.ingest_limit,
                                                 "job_id": getattr(control, "job_id", None), **extra})
                    elif step == "fiches" and settings.analysis_service_url:  # analysis-service
                        res = call_service(analysis_breaker, "analysis", settings.analysis_service_url,
                                           f"/fiches/{session_id}", json={"limit": fiches_limit, **extra})
                    elif step == "synthesis" and settings.synthesis_service_url:  # synthesis-service
                        res = call_service(synthesis_breaker, "synthesis", settings.synthesis_service_url,
                                           f"/synthesis/{session_id}",
                                           json={"fiches_version": PROMPT_VERSION, **extra})
                    else:
                        res = run_step(argv[step])
                except Exception as exc:  # noqa: BLE001 - échec d'une étape : rapporté, le serveur continue
                    res = (1, f"{type(exc).__name__} : {str(exc)[:200]}")
                code, err = res if isinstance(res, tuple) else (res, "")
                if control():
                    control.progress(f"{n}/{len(steps)} {STEP_LABELS[step]} : annulé")
                    broker.publish("job.cancelled", {"job_type": "pipeline", "session_id": session_id, "step": step})
                    return "cancelled", [f"annulé pendant l'étape « {STEP_LABELS[step]} »"]
                if code != 0:
                    control.progress(f"{n}/{len(steps)} {STEP_LABELS[step]} : échec")
                    broker.publish("step.failed", {"session_id": session_id, "step": step, "error": explain_failure(err)})
                    return ("partial" if n > 1 else "failed"), [
                        f"étape « {STEP_LABELS[step]} » en échec : {explain_failure(err)}"]
                control.progress(f"{n}/{len(steps)} {STEP_LABELS[step]} : terminé")
                broker.publish("step.completed", {"session_id": session_id, "step": step, "index": n, "total": len(steps)})
            broker.publish("job.completed", {"job_type": "pipeline", "session_id": session_id, "steps": steps})
            return "completed", []

        try:
            return runner.submit("pipeline", session_id, work, wait=wait_jobs)
        except RuntimeError as exc:
            raise HTTPException(409, str(exc))

    @app.get("/research-sessions", dependencies=protected)
    def list_sessions() -> list[dict]:
        return store.sessions()

    @app.get("/research-sessions/{session_id}", dependencies=protected)
    def get_session(session_id: str, user: User = Depends(current_user)) -> dict:
        check_session_id(session_id)
        if user.role == "client":
            session = store.session(session_id)
            return {"session": {k: session.get(k) for k in ("id", "filters", "rules_version", "status", "stats")},
                    "jobs": []}
        jobs = [j.model_dump(mode="json") for j in runner.all_jobs() if j.session_id == session_id]
        try:
            session = store.session(session_id)
        except HTTPException:
            if not jobs:
                raise
            session = None
        return {"session": session, "jobs": jobs}

    @app.get("/jobs/{job_id}", dependencies=restricted)
    def get_job(job_id: str) -> Job:
        job = runner.get(job_id)
        if not job:
            raise HTTPException(404, "traitement introuvable")
        return job

    @app.post("/jobs/{job_id}/cancel", dependencies=restricted)
    def cancel_job(job_id: str) -> Job:
        job = runner.cancel(job_id)
        if not job:
            raise HTTPException(404, "traitement introuvable")
        return job

    # --- résultats ---------------------------------------------------------------

    SORTS = {"rank": lambda p: p.get("rank") or 0, "year": lambda p: p.get("publication_year") or 0,
             "citations": lambda p: p.get("cited_by_count") or 0}

    @app.get("/sessions/{session_id}/papers", dependencies=protected)
    def papers(session_id: str, access: str | None = None, limit: int = 100, offset: int = 0,
               sort: Literal["rank", "year", "citations"] = "rank", order: Literal["asc", "desc"] | None = None,
               year_min: int | None = None, year_max: int | None = None, has_fiche: bool | None = None,
               q: str | None = None, keyword: str | None = None) -> dict:
        """Articles de la session. Tri : pertinence (rang OpenAlex), année ou citations ; ordre par défaut :
        le plus pertinent, le plus récent, le plus cité d'abord. Filtres : accès, années, fiche, texte du titre,
        mot-clé OpenAlex. `shared_keywords` : mots-clés communs à au moins deux des articles retenus par les
        autres filtres, les plus fréquents d'abord."""
        all_items = store.papers(session_id)
        with_fiche = store.fiche_ids(session_id)
        years = [p["publication_year"] for p in all_items if p.get("publication_year")]
        items = all_items
        if access:
            items = [p for p in items if p["access_status"] == access]
        if year_min is not None:
            items = [p for p in items if (p.get("publication_year") or 0) >= year_min]
        if year_max is not None:
            items = [p for p in items if (p.get("publication_year") or 0) <= year_max]
        if has_fiche is not None:
            items = [p for p in items if (p["openalex_id"] in with_fiche) == has_fiche]
        if q:
            needle = q.strip().lower()[:200]
            items = [p for p in items if needle in (p.get("title") or "").lower()]
        shared = _shared_keywords(items)
        if keyword:
            wanted = " ".join(keyword.split()).casefold()[:200]
            items = [p for p in items if wanted in _paper_keywords(p)]
        order = order or ("asc" if sort == "rank" else "desc")
        items = sorted(items, key=SORTS[sort], reverse=order == "desc")
        limit, offset = max(1, min(limit, 500)), max(0, offset)
        fields = ("rank", "openalex_id", "doi", "title", "publication_year", "authors", "venue", "access_status",
                  "license", "is_retracted", "landing_page_url", "cited_by_count")
        return {"total": len(items), "offset": offset, "limit": limit, "session_total": len(all_items),
                "with_fiche": len(with_fiche), "years": [min(years), max(years)] if years else None,
                # Sessions collectées avant l'ajout des mots-clés : commande « paper-keywords » pour les compléter.
                "keywords_available": any("keywords" in p for p in all_items), "shared_keywords": shared,
                "items": [{**{k: p.get(k) for k in fields}, "has_fiche": p["openalex_id"] in with_fiche}
                          for p in items[offset:offset + limit]]}

    @app.get("/sessions/{session_id}/selection-check", dependencies=restricted)
    def check_selection(session_id: str, papers: Annotated[str, Query(max_length=20 * MAX_SELECTION)]) -> dict:
        """Mots-clés communs aux articles choisis pour la synthèse (papers=W1,W2,…), et articles sans lien."""
        ids = list(dict.fromkeys(v.strip() for v in papers.split(",") if v.strip()))
        if not 2 <= len(ids) <= MAX_SELECTION or not all(re.match(PAPER_ID_PATTERN, v) for v in ids):
            raise HTTPException(422, f"de 2 à {MAX_SELECTION} identifiants d'articles attendus (W1,W2,…)")
        all_papers = store.papers(session_id)
        by_id = {p["openalex_id"]: p for p in all_papers}
        unknown = [v for v in ids if v not in by_id]
        if unknown:
            raise HTTPException(422, f"articles absents de la session : {', '.join(unknown)}")
        kinds = {}
        for v in ids:
            kinds[v] = _claim_kinds(store.fiche(session_id, v))
        return selection_check([by_id[v] for v in ids], all_papers, kinds)

    @app.get("/papers/{paper_id}/analysis", dependencies=protected)
    def analysis(paper_id: str, session_id: str | None = None) -> dict:
        session_id, paper = store.find_paper(paper_id, session_id)
        fiche = store.fiche(session_id, paper_id)
        # Le résumé est affiché dès la collecte, avant tout traitement (les fiches viennent ensuite).
        return {"session_id": session_id, "paper": {k: paper.get(k) for k in (
                "openalex_id", "doi", "title", "publication_year", "access_status", "landing_page_url", "abstract",
                "authors", "venue", "cited_by_count", "type", "is_retracted", "rank")},
                "fiches_version": store.fiches_version_for(session_id) if fiche else None, "fiche": fiche,
                "status": "disponible" if fiche else "aucune fiche générée pour cet article"}

    @app.get("/sessions/{session_id}/synthesis", dependencies=protected)
    def synthesis(session_id: str) -> dict:
        return {"synthesis": store.synthesis(session_id), "coverage": store.coverage(session_id)}

    @app.get("/sessions/{session_id}/forecasts", dependencies=protected)
    def forecasts(session_id: str) -> dict:
        session = store.session(session_id)
        t = store.trends(session_id)
        profile = store.trend_profile(session_id)
        expression = session_expression(session["filters"])
        return {"session_query": expression, "trend_query": t["series"]["query"],
                "same_query": expression == t["series"]["query"],
                "topic_label": profile["domain_fr"], "reference_label": profile["reference_label"],
                "reference_subfield": profile["reference_subfield"],
                "inferred_profile": profile["slug"] != "xai",
                "evaluation": t.get("evaluation", []),
                "by_horizon": t.get("by_horizon", {}),
                "chosen_model": t["chosen_model"], "chosen_reason": _choice_reason(t), "scores": t["scores"],
                "tested": bool(t["scores"]) if t.get("policy") else bool(t.get("cutoffs", True)),
                "forecast": t["forecast"], "baseline_forecast": t["baseline_forecast"],
                "series": t["series"]["points"], "notes": t["series"]["notes"],
                "keywords": _filter_declining(store.keywords(session_id))}

    @app.get("/sessions/{session_id}/report", dependencies=restricted)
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

    from ..services.common import CircuitBreaker, ServiceUnavailable, call_from_thread

    forecast_breaker = CircuitBreaker("forecast")
    collection_breaker = CircuitBreaker("collection")
    rag_breaker = CircuitBreaker("rag")
    analysis_breaker = CircuitBreaker("analysis")
    synthesis_breaker = CircuitBreaker("synthesis")

    def call_service(breaker, name: str, base_url: str, path: str, **kwargs) -> tuple[int, str]:
        """Étape d'un traitement long confiée à un service : (code, messages d'erreur), comme une commande."""
        try:
            r = call_from_thread(name, base_url, internal_token, breaker, "POST", path,
                                 transport=service_transport, timeout_s=settings.service_step_timeout_s, **kwargs)
        except ServiceUnavailable as exc:
            return 1, str(exc)
        if r.status_code != 200:
            return 1, f"service « {name} » : HTTP {r.status_code} {r.text[:200]}"
        body = r.json()
        return int(body.get("code", 1)), str(body.get("stderr") or "")

    # --- suggestions de requête pendant la saisie ----------------------------
    suggest_client = None
    if settings.collection_service_url:  # la clé OpenAlex reste dans collection-service
        from ..services.common import ServiceClient

        suggest_client = ServiceClient("suggest", settings.collection_service_url, internal_token, timeout_s=15.0,
                                       transport=service_transport)  # disjoncteur distinct de la collecte
        clients.append(suggest_client)

    @app.get("/suggestions", dependencies=restricted)
    async def suggestions(q: Annotated[str, Query(min_length=3, max_length=80)]) -> dict:
        """Suggestions facultatives : en cas de panne, une liste vide, jamais une erreur pour l'utilisateur."""
        if suggest_client is not None:
            try:
                r = await suggest_client.get("/suggest", params={"q": q})
            except ServiceUnavailable:
                return {"suggestions": []}
            return r.json() if r.status_code == 200 else {"suggestions": []}

        def local() -> list[dict]:
            with make_client() as client:
                return suggest(client, q)

        try:
            return {"suggestions": await run_in_threadpool(local)}
        except OpenAlexError:
            return {"suggestions": []}

    report_client = None
    if settings.report_service_url:
        from ..services.common import ServiceClient

        report_client = ServiceClient("report", settings.report_service_url, internal_token,
                                      transport=service_transport)
        clients.append(report_client)

    @app.get("/sessions/{session_id}/report.pdf", dependencies=protected, response_class=Response)
    async def report_pdf(session_id: str) -> Response:
        check_session_id(session_id)
        version = store.fiches_version_for(session_id)
        if report_client is not None:  # report-service (microservice)
            from ..services.common import ServiceUnavailable

            try:
                r = await report_client.get(f"/reports/{session_id}.pdf", params={"fiches_version": version})
            except ServiceUnavailable as exc:
                raise HTTPException(503, f"{exc} ; réessayez dans quelques instants")
            if r.status_code == 404:
                raise HTTPException(404, "session introuvable")
            if r.status_code != 200:
                raise HTTPException(502, f"service « report » : réponse HTTP {r.status_code}")
            pdf = r.content
        else:  # monolithe : module appelé directement (dans un fil, pour ne pas bloquer la boucle)
            from starlette.concurrency import run_in_threadpool

            try:
                pdf = await run_in_threadpool(build_pdf, settings.sciforecast_data_dir, session_id, version)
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
