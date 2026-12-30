"""Collecte d'un corpus : articles les plus cités d'abord, contrôle strict des critères, dédoublonnage.

Règles (version 2) : un résumé valide et au moins une citation sont obligatoires ; la pagination continue jusqu'au
nombre d'articles VALIDES demandé, jusqu'à épuisement des résultats, ou jusqu'à une limite (budget, erreur,
annulation). OpenAlex filtre et trie ; tout est revérifié ici.
"""

import logging
import uuid
from collections import Counter
from collections.abc import Callable

from pydantic import ValidationError

from .connectors.openalex import EXTRA_PARAMS, MAX_PER_PAGE, OpenAlexClient, OpenAlexError, build_filter, now_utc, parse_work
from .dedup import deduplicate
from .models import DuplicateRecord, ExclusionRecord, Paper, ResearchSession, SearchFilters
from .relevance import mentioned_only_in_passing, required_terms

log = logging.getLogger(__name__)


class CollectionResult:
    def __init__(self, session: ResearchSession, papers: list[Paper],
                 duplicates: list[DuplicateRecord], exclusions: list[ExclusionRecord]) -> None:
        self.session = session
        self.papers = papers
        self.duplicates = duplicates
        self.exclusions = exclusions


def _check_filters(p: Paper, f: SearchFilters, terms: list[str]) -> tuple[str, str] | None:
    """Contrôle côté client (F01) : on ne fait pas confiance aveuglément au filtrage de la source.
    Renvoie (catégorie, raison) si l'article est écarté."""
    if not (f.year_start <= p.publication_year <= f.year_end):
        return "other", f"année {p.publication_year} hors de la plage {f.year_start}-{f.year_end}"
    if f.types and p.type not in f.types:
        return "other", f"type {p.type!r} non demandé"
    if f.languages and p.language not in f.languages:
        return "other", f"langue {p.language!r} non demandée"
    if not p.title:
        return "other", "titre absent"
    if p.is_pulled:
        notices = ", ".join(p.pull_notices) or "aucune notice connue"
        return "other", f"travail rétracté ou retiré (is_pulled) ; notices : {notices} ; doi={p.doi}"
    if not p.abstract:
        return "no_abstract", "résumé absent, vide ou générique"
    if p.cited_by_count < f.required_citations:
        return "no_citation", f"{p.cited_by_count} citations < seuil {f.required_citations}"
    if mentioned_only_in_passing(p.title, p.abstract, terms, f.keywords):
        return "off_topic", "sujet mentionné une seule fois, à la fin du résumé, et absent du titre"
    return None


def _by_citations(papers: list[Paper]) -> list[Paper]:
    """Plus cités d'abord ; à égalité, le plus récent. Le rang devient la position dans ce classement."""
    ordered = sorted(papers, key=lambda p: p.publication_date or str(p.publication_year), reverse=True)
    ordered.sort(key=lambda p: p.cited_by_count, reverse=True)
    for rank, paper in enumerate(ordered, start=1):
        paper.rank = rank
    return ordered


def collect(filters: SearchFilters, client: OpenAlexClient, max_cost_usd: float | None = None,
            should_stop: Callable[[], bool] | None = None, session_id: str | None = None,
            on_progress: Callable[[dict], None] | None = None) -> CollectionResult:
    """Collecte paginée. `max_cost_usd` plafonne le coût API de la session (NF05).
    `should_stop` est consulté entre deux pages : s'il renvoie vrai, la collecte s'arrête proprement et la
    session est marquée partielle. `on_progress` reçoit les compteurs après chaque page."""
    filter_str = build_filter(filters)
    session = ResearchSession(
        id=session_id or now_utc().strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:6],
        filters=filters,
        rules_version=2,
        request_filter=filter_str,
        request_params=dict(EXTRA_PARAMS),
        started_at=now_utc(),
    )
    stats = session.stats
    target = stats.target = filters.max_results
    terms = required_terms(filters.query)
    candidates: list[Paper] = []
    exclusions: list[ExclusionRecord] = []
    rejected: Counter = Counter()
    unique: list[Paper] = []
    duplicates: list[DuplicateRecord] = []

    def report(state: str) -> None:
        if on_progress is None:
            return
        valid = min(len(unique), target)
        on_progress({"state": state, "stop_reason": stats.stop_reason, "target": target, "valid": valid,
                     "remaining": target - valid, "percent": round(100 * valid / target),
                     "examined": stats.raw_records, "no_abstract": rejected["no_abstract"],
                     "no_citation": rejected["no_citation"], "off_topic": rejected["off_topic"],
                     "other": rejected["other"], "duplicates": len(duplicates), "pages": stats.pages_fetched,
                     "matching": stats.source_total_count})

    report("running")
    try:
        # Toujours des pages complètes : moins de requêtes, même coût par requête.
        for page in client.iter_pages(filter_str, per_page=MAX_PER_PAGE):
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
                    rejected["other"] += 1
                    exclusions.append(ExclusionRecord(openalex_id=str(work.get("id")), reason=f"enregistrement illisible : {exc}"))
                    continue
                verdict = _check_filters(paper, filters, terms)
                if verdict:
                    rejected[verdict[0]] += 1
                    exclusions.append(ExclusionRecord(openalex_id=paper.openalex_id, reason=verdict[1]))
                    continue
                candidates.append(paper)
            unique, duplicates = deduplicate(candidates)
            report("running")
            if len(unique) >= target:
                stats.stop_reason = "target_reached"
                break
            if not (page.results and page.next_cursor):
                break
            if max_cost_usd is not None and session.cost_usd >= max_cost_usd:
                session.errors.append(
                    f"budget atteint : {session.cost_usd:.4f} $ >= {max_cost_usd:.4f} $ ; collecte arrêtée"
                )
                session.partial = True
                stats.stop_reason = "budget"
                log.warning("Budget de session atteint, collecte arrêtée")
                break
            if should_stop is not None and should_stop():
                session.errors.append("annulation demandée ; collecte arrêtée")
                session.partial = True
                stats.stop_reason = "cancelled"
                break
    except OpenAlexError as exc:
        session.errors.append(str(exc))
        session.partial = True
        stats.stop_reason = "error"
        log.error("Collecte interrompue : %s", exc)

    papers = _by_citations(unique)[:target]
    if stats.stop_reason is None:
        stats.stop_reason = "target_reached" if len(papers) >= target else "exhausted"
    if len(papers) < target:
        why = {"exhausted": "tous les résultats d'OpenAlex pour cette recherche ont été examinés",
               "budget": "budget de la session atteint", "cancelled": "collecte annulée",
               "error": "OpenAlex a interrompu la collecte"}.get(stats.stop_reason, "")
        session.errors.append(f"{len(papers)} article(s) valides sur {target} demandés : {why}.")

    stats.retained = len(papers)
    stats.duplicates = len(duplicates)
    stats.excluded = len(exclusions)
    stats.no_abstract, stats.no_citation = rejected["no_abstract"], rejected["no_citation"]
    stats.off_topic = rejected["off_topic"]
    stats.by_access_status = dict(Counter(p.access_status.value for p in papers))
    session.finished_at = now_utc()
    if session.partial:
        session.status = "partial" if papers else "failed"
    else:
        session.status = "completed"
    report("done")
    return CollectionResult(session, papers, duplicates, exclusions)
