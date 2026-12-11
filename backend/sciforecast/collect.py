"""Collecte d'un corpus : pagination, contrôle strict des filtres, dédoublonnage, statistiques."""

import logging
import uuid
from collections import Counter
from collections.abc import Callable

from pydantic import ValidationError

from .connectors.openalex import EXTRA_PARAMS, MAX_PER_PAGE, OpenAlexClient, OpenAlexError, build_filter, now_utc, parse_work
from .dedup import deduplicate
from .models import DuplicateRecord, ExclusionRecord, Paper, ResearchSession, SearchFilters

log = logging.getLogger(__name__)


class CollectionResult:
    def __init__(self, session: ResearchSession, papers: list[Paper],
                 duplicates: list[DuplicateRecord], exclusions: list[ExclusionRecord]) -> None:
        self.session = session
        self.papers = papers
        self.duplicates = duplicates
        self.exclusions = exclusions


def _check_filters(p: Paper, f: SearchFilters) -> str | None:
    """Contrôle côté client (F01) : on ne fait pas confiance aveuglément au filtrage de la source."""
    if not (f.year_start <= p.publication_year <= f.year_end):
        return f"année {p.publication_year} hors de la plage {f.year_start}-{f.year_end}"
    if f.types and p.type not in f.types:
        return f"type {p.type!r} non demandé"
    if f.languages and p.language not in f.languages:
        return f"langue {p.language!r} non demandée"
    if f.min_citations and p.cited_by_count < f.min_citations:
        return f"{p.cited_by_count} citations < seuil {f.min_citations}"
    if not p.title:
        return "titre absent"
    if p.is_pulled:
        notices = ", ".join(p.pull_notices) or "aucune notice connue"
        return f"travail rétracté ou retiré (is_pulled) ; notices : {notices} ; doi={p.doi}"
    return None


def collect(filters: SearchFilters, client: OpenAlexClient, max_cost_usd: float | None = None,
            should_stop: Callable[[], bool] | None = None, session_id: str | None = None) -> CollectionResult:
    """Collecte paginée. `max_cost_usd` plafonne le coût API de la session (NF05).
    `should_stop` est consulté entre deux pages : s'il renvoie vrai, la collecte s'arrête proprement et la
    session est marquée partielle (annulation demandée par l'API)."""
    filter_str = build_filter(filters)
    session = ResearchSession(
        id=session_id or now_utc().strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:6],
        filters=filters,
        request_filter=filter_str,
        request_params=dict(EXTRA_PARAMS),
        started_at=now_utc(),
    )
    stats = session.stats
    candidates: list[Paper] = []
    exclusions: list[ExclusionRecord] = []
    per_page = min(MAX_PER_PAGE, filters.max_results)

    try:
        for page in client.iter_pages(filter_str, per_page=per_page):
            stats.pages_fetched += 1
            stats.cache_hits += int(page.from_cache)
            session.cost_usd += page.cost_usd
            if stats.source_total_count is None:
                stats.source_total_count = page.total_count
            retrieved_at = now_utc()
            for work in page.results:
                stats.raw_records += 1
                try:
                    paper = parse_work(work, rank=stats.raw_records, retrieved_at=retrieved_at)
                except (KeyError, TypeError, ValueError, ValidationError) as exc:
                    exclusions.append(ExclusionRecord(openalex_id=str(work.get("id")), reason=f"enregistrement illisible : {exc}"))
                    continue
                reason = _check_filters(paper, filters)
                if reason:
                    exclusions.append(ExclusionRecord(openalex_id=paper.openalex_id, reason=reason))
                    continue
                candidates.append(paper)
            if len(deduplicate(candidates)[0]) >= filters.max_results:
                break
            more_pages = bool(page.results and page.next_cursor)
            if more_pages and max_cost_usd is not None and session.cost_usd >= max_cost_usd:
                session.errors.append(
                    f"budget atteint : {session.cost_usd:.4f} $ >= {max_cost_usd:.4f} $ ; collecte arrêtée"
                )
                session.partial = True
                log.warning("Budget de session atteint, collecte arrêtée")
                break
            if more_pages and should_stop is not None and should_stop():
                session.errors.append("annulation demandée ; collecte arrêtée")
                session.partial = True
                break
    except OpenAlexError as exc:
        session.errors.append(str(exc))
        session.partial = True
        log.error("Collecte interrompue : %s", exc)

    unique, duplicates = deduplicate(candidates)
    papers = unique[: filters.max_results]

    stats.retained = len(papers)
    stats.duplicates = len(duplicates)
    stats.excluded = len(exclusions)
    stats.by_access_status = dict(Counter(p.access_status.value for p in papers))
    session.finished_at = now_utc()
    if session.partial:
        session.status = "partial" if papers else "failed"
    else:
        session.status = "completed"
    return CollectionResult(session, papers, duplicates, exclusions)
