"""Interface en ligne de commande du jalon J1.

Exemples :
    python -m sciforecast.cli init-db
    python -m sciforecast.cli collect --max-results 100
"""

import argparse
import logging
import sys

from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError

from .collect import collect
from .config import PILOT_LANGUAGES, PILOT_QUERY, PILOT_TYPES, PILOT_YEAR_END, PILOT_YEAR_START, Settings, get_settings
from .connectors.openalex import OpenAlexClient
from .export import export_corpus
from .models import AccessFilter, SearchFilters


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="sciforecast")
    sub = p.add_subparsers(dest="command", required=True)

    sub.add_parser("init-db", help="Créer les tables PostgreSQL")

    c = sub.add_parser("collect", help="Collecter un corpus depuis OpenAlex")
    c.add_argument("--query", default=PILOT_QUERY)
    c.add_argument("--year-start", type=int, default=PILOT_YEAR_START)
    c.add_argument("--year-end", type=int, default=PILOT_YEAR_END)
    c.add_argument("--types", default=",".join(PILOT_TYPES), help="séparés par des virgules")
    c.add_argument("--languages", default=",".join(PILOT_LANGUAGES), help="séparés par des virgules")
    c.add_argument("--access", choices=[a.value for a in AccessFilter], default=AccessFilter.ALL.value)
    c.add_argument("--min-citations", type=int, default=None)
    c.add_argument("--max-results", type=int, default=100)
    c.add_argument("--max-cost-usd", type=float, default=None, help="remplace MAX_COST_USD_PER_SESSION")
    c.add_argument("--no-cache", action="store_true")
    c.add_argument("--no-db", action="store_true", help="exporter en fichiers uniquement")
    return p


def _engine(settings: Settings):
    from .storage.db import make_engine  # import tardif : la base est optionnelle

    if settings.database_url is None:
        return None
    return make_engine(settings.database_url.get_secret_value())


def _init_db(settings: Settings) -> int:
    from .storage.db import init_db

    engine = _engine(settings)
    if engine is None:
        print("SCIFORECAST_DATABASE_URL absente du fichier .env.", file=sys.stderr)
        return 2
    try:
        init_db(engine)
    except SQLAlchemyError as exc:
        print(f"Connexion à la base impossible : {type(exc).__name__}. PostgreSQL est-il démarré ?", file=sys.stderr)
        return 1
    print("Tables créées (ou déjà présentes).")
    return 0


def _collect(args: argparse.Namespace, settings: Settings) -> int:
    try:
        filters = SearchFilters(
            query=args.query,
            year_start=args.year_start,
            year_end=args.year_end,
            types=[t for t in args.types.split(",") if t],
            languages=[lang for lang in args.languages.split(",") if lang],
            access=AccessFilter(args.access),
            min_citations=args.min_citations,
            max_results=args.max_results,
        )
    except ValidationError as exc:
        print(f"Paramètres invalides :\n{exc}", file=sys.stderr)
        return 2

    if settings.openalex_api_key is None:
        print("Avertissement : OPENALEX_API_KEY absente, quota partagé de 0,10 $/jour.", file=sys.stderr)
    budget = args.max_cost_usd if args.max_cost_usd is not None else settings.max_cost_usd_per_session

    with OpenAlexClient(
        base_url=settings.openalex_base_url,
        api_key=settings.openalex_api_key.get_secret_value() if settings.openalex_api_key else None,
        mailto=settings.openalex_mailto,
        timeout_s=settings.openalex_timeout_s,
        max_retries=settings.openalex_max_retries,
        cache_dir=None if args.no_cache else settings.sciforecast_data_dir / "cache" / "openalex",
        cache_ttl_hours=settings.openalex_cache_ttl_hours,
    ) as client:
        result = collect(filters, client, max_cost_usd=budget)

    out = export_corpus(result, settings.sciforecast_data_dir / "corpus")
    s = result.session
    print(f"Session {s.id} : {s.status}")
    print(f"  Total OpenAlex : {s.stats.source_total_count} | bruts : {s.stats.raw_records} | "
          f"retenus : {s.stats.retained} | doublons : {s.stats.duplicates} | exclus : {s.stats.excluded}")
    print(f"  Accès : {s.stats.by_access_status}")
    print(f"  Coût : {s.cost_usd:.4f} $ (budget {budget:.4f} $) | pages : {s.stats.pages_fetched} "
          f"(cache : {s.stats.cache_hits})")
    for err in s.errors:
        print(f"  ERREUR : {err}", file=sys.stderr)
    print(f"  Export : {out}")

    exit_code = 0 if s.status == "completed" else 1
    if args.no_db:
        return exit_code
    engine = _engine(settings)
    if engine is None:
        print("  Base : non configurée (SCIFORECAST_DATABASE_URL absente), export fichiers seulement.")
        return exit_code

    from .storage.db import init_db, save_collection

    try:
        init_db(engine)
        job_id = save_collection(engine, result)
    except SQLAlchemyError as exc:
        print(f"  Base : échec de l'enregistrement ({type(exc).__name__}). L'export fichiers reste valide.",
              file=sys.stderr)
        return 1
    print(f"  Base : session enregistrée (job {job_id})")
    return exit_code


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    # httpx journalise l'URL complète, qui contient api_key : ne jamais l'afficher (NF01).
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    args = _parser().parse_args(argv)
    settings = get_settings()

    if args.command == "init-db":
        return _init_db(settings)
    return _collect(args, settings)


if __name__ == "__main__":
    raise SystemExit(main())
