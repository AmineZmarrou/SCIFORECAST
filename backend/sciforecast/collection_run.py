"""Collecte d'une session : OpenAlex, export des fichiers (référence), enregistrement en base (optionnel).
Même code pour l'orchestrateur (repli monolithique) et pour collection-service."""

from collections.abc import Callable
from pathlib import Path

from . import progress
from .collect import collect
from .export import export_corpus
from .models import SearchFilters


def run_collection(filters: SearchFilters, session_id: str, budget: float, data_dir: Path, make_client: Callable,
                   database_url: str | None, should_stop: Callable[[], bool]) -> tuple[str, list[str]]:
    on_progress = progress.writer(data_dir / "corpus" / session_id / progress.FILE)
    with make_client() as client:
        result = collect(filters, client, max_cost_usd=budget, should_stop=should_stop, session_id=session_id,
                         on_progress=on_progress)
    export_corpus(result, data_dir / "corpus")
    errors = list(result.session.errors)
    if database_url is not None:  # base optionnelle : l'export fichiers reste la référence
        try:
            from .storage.db import init_db, make_engine, save_collection

            engine = make_engine(database_url)
            init_db(engine)
            save_collection(engine, result)
        except Exception as exc:  # noqa: BLE001 - rapporté dans le traitement, sans l'URL
            errors.append(f"enregistrement en base impossible ({type(exc).__name__}) ; export fichiers fait")
    return result.session.status, errors
