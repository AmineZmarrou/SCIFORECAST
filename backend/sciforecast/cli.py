"""Interface en ligne de commande du jalon J1.

Exemples :
    python -m sciforecast.cli init-db
    python -m sciforecast.cli collect --max-results 100
"""

import argparse
from pathlib import Path
import json
from collections import Counter
import logging
import sys

from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError

from .collect import collect
from .config import (
    PILOT_LANGUAGES, PILOT_QUERY, PILOT_SESSION_ID, PILOT_TYPES, PILOT_YEAR_END, PILOT_YEAR_START, Settings,
    get_settings,
)
from .connectors.openalex import OpenAlexClient
from .export import export_corpus
from .models import SearchFilters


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
    c.add_argument("--keywords", default="", help="séparés par des virgules ; au moins un doit apparaître")
    c.add_argument("--min-citations", type=int, default=None, help="au moins 1 dans tous les cas")
    c.add_argument("--max-results", type=int, default=100)
    c.add_argument("--max-cost-usd", type=float, default=None, help="remplace MAX_COST_USD_PER_SESSION")
    c.add_argument("--no-cache", action="store_true")
    c.add_argument("--no-db", action="store_true", help="exporter en fichiers uniquement")

    g = sub.add_parser("ingest", help="Télécharger (accès ouvert), extraire, découper et indexer une session")
    g.add_argument("--session", default=PILOT_SESSION_ID)
    g.add_argument("--limit", type=int, default=None, help="nombre d'articles (par rang)")
    g.add_argument("--force", action="store_true", help="tout retraiter au lieu de reprendre")
    g.add_argument("--papers", type=_paper_list, default=None, help="seulement ces articles (W1,W2,…)")

    s = sub.add_parser("search", help="Recherche hybride dans les fragments indexés")
    s.add_argument("query")
    s.add_argument("--limit", type=int, default=5)

    f = sub.add_parser("fiches", help="Générer les fiches scientifiques avec le LLM")
    f.add_argument("--session", default=PILOT_SESSION_ID)
    f.add_argument("--limit", type=int, default=20)
    f.add_argument("--force", action="store_true", help="régénérer les fiches existantes")
    f.add_argument("--papers", type=_paper_list, default=None, help="seulement ces articles (W1,W2,…)")
    f.add_argument("--reverify", action="store_true",
                   help="revérifier les fiches existantes sans rappeler le LLM")

    y = sub.add_parser("synthesis", help="J3 : thèmes, convergences, contradictions et synthèse")
    y.add_argument("--session", default=PILOT_SESSION_ID)
    y.add_argument("--fiches", default=None, help="version de fiches (défaut : REFERENCE_FICHES_VERSION)")
    y.add_argument("--papers", type=_paper_list, default=None,
                   help="synthèse des seuls articles choisis (W1,W2,…) ; défaut : toutes les fiches")

    tr = sub.add_parser("trends", help="J4 : séries normalisées, comparaison à la baseline, prévision")
    tr.add_argument("--year-start", type=int, default=2010)
    tr.add_argument("--year-end", type=int, default=None, help="défaut : année en cours (signalée incomplète)")
    tr.add_argument("--horizon", type=int, default=2)

    kw = sub.add_parser("keywords", help="J4 : mots-clés et sujets émergents ou en recul (F13)")

    topic_help = "profil de sujet : « xai » (défaut) ou chemin d'un JSON (voir sciforecast/topics.py)"
    for p_ in (y, tr, kw):
        p_.add_argument("--topic", default=None, help=topic_help)
    for p_ in (tr, kw):
        p_.add_argument("--out-dir", default=None, help="dossier de sortie (défaut : data/trends)")

    r = sub.add_parser("repair", help="Passe de complétude : réécrire les affirmations rejetées réparables")
    r.add_argument("--session", default=PILOT_SESSION_ID)
    r.add_argument("--source", default="fiche-v4", help="version de fiches à compléter (non modifiée)")
    r.add_argument("--target", default="fiche-v5", help="dossier de sortie")

    sub.add_parser("backtest", help="J5 : tests historiques de la procédure (coupures 2020-2024, F17)")
    sub.add_parser("scenarios", help="J4 : scénarios haut, central, bas, datés et réfutables (F15)")
    nw = sub.add_parser("networks", help="J4 : réseaux de citations et de collaboration de la session (F13)")
    nw.add_argument("--session", default=PILOT_SESSION_ID)

    vf = sub.add_parser("verify", help="J5 : contrôle des preuves (références, rétractations, soutien textuel, F16)")
    vf.add_argument("--session", default=PILOT_SESSION_ID)
    vf.add_argument("--fiches", default=None, help="version de fiches (défaut : REFERENCE_FICHES_VERSION)")

    pk = sub.add_parser("paper-keywords",
                        help="Compléter les mots-clés OpenAlex des articles d'une session collectée avant leur ajout")
    pk.add_argument("--session", required=True)
    pk.add_argument("--force", action="store_true", help="redemander aussi les articles qui ont déjà leurs mots-clés")

    rp = sub.add_parser("report", help="J6 : rapport final de la session en PDF")
    rp.add_argument("--session", default=PILOT_SESSION_ID)
    rp.add_argument("--fiches", default=None, help="version de fiches (défaut : REFERENCE_FICHES_VERSION)")
    rp.add_argument("--out", default=None, help="fichier PDF (défaut : data/reports/rapport-<session>.pdf)")
    return p


def _verify(args: argparse.Namespace, settings: Settings) -> int:
    from .analysis.fiche import Fiche
    from .config import REFERENCE_FICHES_VERSION
    from .documents.ingest import load_chunks
    from .verify.references import RegistryClient, check_reference
    from .verify.support import check_fiche, check_synthesis_ids

    data = settings.sciforecast_data_dir
    corpus = data / "corpus" / args.session
    if not (corpus / "papers.json").exists():
        print(f"Session introuvable : {corpus}", file=sys.stderr)
        return 2
    papers = json.loads((corpus / "papers.json").read_text(encoding="utf-8"))
    with RegistryClient(data / "cache" / "registry", settings.openalex_mailto) as client:
        refs = []
        for i, p in enumerate(sorted(papers, key=lambda p: p.get("rank", 0)), start=1):
            refs.append(check_reference(p, client))
            if i % 20 == 0:
                print(f"  références vérifiées : {i}/{len(papers)}", flush=True)

    version = args.fiches or REFERENCE_FICHES_VERSION
    fiches_dir = data / "fiches" / args.session / version
    support, missing_ids = [], []
    if fiches_dir.is_dir():
        chunks = load_chunks(data / "documents" / args.session)
        fiches = [Fiche.model_validate_json(p.read_text(encoding="utf-8")) for p in sorted(fiches_dir.glob("*.json"))]
        for f in fiches:
            support += check_fiche(f, chunks.get(f.paper_id, []))
        syn_path = data / "synthesis" / args.session / "synthesis.json"
        if syn_path.exists():
            missing_ids = check_synthesis_ids(json.loads(syn_path.read_text(encoding="utf-8")),
                                              {s["claim_id"] for s in support})

    statuses = Counter(r.status for r in refs)
    flagged = [r for r in refs if r.retraction_flag]
    other_notices = [r for r in refs if r.notices and not r.retraction_flag]
    result = {"session_id": args.session, "fiches_version": version,
              "references": {"counts": dict(statuses), "items": [dict(r.model_dump(), retraction_flag=r.retraction_flag)
                                                                  for r in refs]},
              "retractions": [r.openalex_id for r in flagged],
              "support": {"counts": dict(Counter(s["status"] for s in support)), "items": support},
              "synthesis_unknown_ids": missing_ids}
    out = data / "verification" / args.session
    out.mkdir(parents=True, exist_ok=True)
    (out / "verification.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")

    print(f"Références ({len(refs)}) : {dict(statuses)}")
    for r in refs:
        if r.status in ("métadonnées différentes", "introuvable", "erreur"):
            print(f"  {r.status} : {r.openalex_id} {r.doi} — {r.detail}")
    print(f"Rétractations ou avis graves : {len(flagged)} " + ", ".join(
        f"{r.openalex_id} ({'OpenAlex' if r.openalex_retracted else ''}{' ' if r.openalex_retracted and r.notices else ''}"
        f"{', '.join(n['type'] for n in r.notices)})" for r in flagged))
    if other_notices:
        print(f"Autres avis (corrections) : " + ", ".join(f"{r.openalex_id} ({', '.join(n['type'] for n in r.notices)})"
                                                   for r in other_notices))
    print(f"Soutien textuel ({version}) : {dict(Counter(s['status'] for s in support))}")
    for s in support:
        if s["status"] != "soutenue":
            print(f"  à revoir : {s['claim_id']} ({s['field']}) — {s['problem']}")
    print(f"Identifiants de la synthèse sans affirmation : {missing_ids or 'aucun'}")
    print(f"Résultats : {out / 'verification.json'}")
    return 0


def _networks(args: argparse.Namespace, settings: Settings) -> int:
    from .api.store import SESSION_RE
    from .trends.networks import build

    if not SESSION_RE.match(args.session):
        print("Identifiant de session invalide.", file=sys.stderr)
        return 2
    corpus = settings.sciforecast_data_dir / "corpus" / args.session / "papers.json"
    if not corpus.exists():
        print(f"Session introuvable : {args.session}", file=sys.stderr)
        return 2
    papers = json.loads(corpus.read_text(encoding="utf-8"))
    with OpenAlexClient(
        base_url=settings.openalex_base_url,
        api_key=settings.openalex_api_key.get_secret_value() if settings.openalex_api_key else None,
        mailto=settings.openalex_mailto, timeout_s=settings.openalex_timeout_s,
        max_retries=settings.openalex_max_retries,
    ) as client:
        r = build(client, args.session, papers)
    out = settings.sciforecast_data_dir / "trends" / args.session
    out.mkdir(parents=True, exist_ok=True)
    (out / "networks.json").write_text(r.model_dump_json(indent=1), encoding="utf-8")
    print(f"Citations : {r.citation_edges} liens internes entre {r.papers} articles "
          f"({r.papers_with_references} avec références) ; isolés : {r.isolated_papers}")
    for p in r.most_cited_in_corpus[:5]:
        print(f"  cité {p['cited_by_corpus']}× par le corpus : {p['id']} ({p['year']}) {str(p['title'])[:70]}")
    for p in r.common_references[:5]:
        print(f"  référence commune ({p['cited_by_corpus']} articles) : {p['id']} ({p['year']}) {str(p['title'])[:60]}")
    print(f"Collaboration : {r.authors} auteurs, {r.coauthor_edges} liens, {r.collaboration_components} groupes "
          f"(le plus grand : {r.largest_component_authors} auteurs) ; articles internationaux : "
          + (f"{r.international_share:.0%}" if r.international_share is not None else "inconnu"))
    print("  pays : " + ", ".join(f"{c['country']} {c['papers']}" for c in r.countries[:8]))
    for n in r.notes:
        print(f"  Note : {n}")
    print(f"Coût : {r.cost_usd:.4f} $ | résultats : {out / 'networks.json'}")
    return 0


def _scenarios(settings: Settings) -> int:
    """J4 F15 : scénarios à partir de la série de J4 ; preuves vérifiées contre les fiches de référence."""
    from .config import REFERENCE_FICHES_VERSION
    from .synthesis.claims import load_claims
    from .trends.scenarios import check_evidence, check_wording, compute

    data = settings.sciforecast_data_dir
    path = data / "trends" / "trends.json"
    if not path.exists():
        print("Lancez d'abord : python -m sciforecast.cli trends", file=sys.stderr)
        return 2
    t = json.loads(path.read_text(encoding="utf-8"))
    pts = [p for p in t["series"]["points"] if p["complete"] and p["share"] is not None]
    first = next(p["year"] for p in pts if p["counts"]["xai_in_ai"] >= 20)
    pts = [p for p in pts if p["year"] >= first]
    years, shares = [p["year"] for p in pts], [p["share"] for p in pts]
    fiches = data / "fiches" / PILOT_SESSION_ID / REFERENCE_FICHES_VERSION
    missing = check_evidence({c.claim_id for c in load_claims(fiches)}) if fiches.is_dir() else ["fiches absentes"]
    bad = check_wording()
    if missing or bad:
        print(f"Scénarios refusés : preuves introuvables {missing} ; formulations interdites {bad}", file=sys.stderr)
        return 1
    result = compute(years[-1], shares[-1], years, shares)
    result["evidence_checked_against"] = REFERENCE_FICHES_VERSION
    out = data / "trends" / "scenarios.json"
    out.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    fmt = lambda v: "—" if v is None else f"{v:.2%}"  # noqa: E731
    print(f"Scénarios établis le {result['made_on']}, base {result['base_year']} = {result['base_share']:.2%}")
    for s in result["scenarios"]:
        bands = " ; ".join(f"{y} : ]{fmt(lo)} ; {fmt(hi)}]" for y, (lo, hi) in s["bands"].items())
        print(f"  {s['label']}\n    bandes {bands}\n    modèles de J4 dans la bande : {', '.join(s['models_in_band']) or 'aucun'}")
    print(f"  Dates de vérification : {result['check_dates']}")
    print(f"Résultats : {out}")
    return 0


def _backtest(settings: Settings) -> int:
    """J5 (docs/J5_protocole_backtesting.md) : rejoue la procédure de J4 aux coupures historiques, sur la série
    de J4 (data/trends/trends.json), sans nouvel appel à OpenAlex."""
    from .trends.historical import replay, summarize

    path = settings.sciforecast_data_dir / "trends" / "trends.json"
    if not path.exists():
        print("Lancez d'abord : python -m sciforecast.cli trends", file=sys.stderr)
        return 2
    t = json.loads(path.read_text(encoding="utf-8"))
    pts = [p for p in t["series"]["points"] if p["complete"] and p["share"] is not None]
    first = next(p["year"] for p in pts if p["counts"]["xai_in_ai"] >= 20)
    pts = [p for p in pts if p["year"] >= first]
    years, values = [p["year"] for p in pts], [p["share"] for p in pts]
    breaks = [p["year"] for p in pts if p.get("coverage_break")]
    plan = [("F17", 2020, 2, 5), ("F17", 2021, 2, 5), ("F17", 2022, 2, 5), ("supplémentaire", 2023, 2, 5),
            ("supplémentaire", 2024, 1, 5), ("exploratoire", 2020, 2, 3), ("exploratoire", 2021, 2, 3)]
    windows, official, explore = [], [], []
    for kind, cutoff, h, mh in plan:
        choice, preds = replay(years, values, cutoff, h, min_history=mh)
        windows.append({"kind": kind, "min_history": mh, "choice": choice.model_dump(),
                        "predictions": [dict(p.model_dump(), rel_error=p.rel_error, in_interval=p.in_interval)
                                        for p in preds]})
        (explore if kind == "exploratoire" else official).extend(preds)
        print(f"[{kind}] coupure {cutoff} (h={h}, min {mh} ans) : {choice.reason}")
        for p in preds:
            if p.method in ("procedure", "baseline"):
                band = f" [{p.low:.2%} ; {p.high:.2%}]" if p.low is not None else ""
                flag = " (rupture de couverture)" if p.target_year in breaks else ""
                print(f"    {p.method:<9} {p.model:<11} {p.target_year} : prévu {p.forecast:.3%}{band}, "
                      f"observé {p.observed:.3%}, erreur {p.rel_error:.0%}{flag}")
    result = {"series_years": [years[0], years[-1]], "coverage_breaks": breaks,
              "official": [s.model_dump() for s in summarize(official)],
              "exploratory": [s.model_dump() for s in summarize(explore)],
              "official_without_breaks": [s.model_dump() for s in summarize(
                  [p for p in official if p.target_year not in breaks])],
              "windows": windows}
    out = settings.sciforecast_data_dir / "trends" / "backtest_j5.json"
    out.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    for name in ("official", "official_without_breaks", "exploratory"):
        print(f"== {name}")
        for s in result[name]:
            iv = f", dans l'intervalle {s['in_interval']}/{s['with_interval']}" if s["with_interval"] else ""
            print(f"   {s['method']:<12} n={s['n']} erreur relative moyenne {s['mape']:.1%}{iv}")
    print(f"Résultats : {out}")
    return 0


def _report(args: argparse.Namespace, settings: Settings) -> int:
    from pathlib import Path

    from .config import REFERENCE_FICHES_VERSION
    from .report.pdf import build_pdf

    try:
        pdf = build_pdf(settings.sciforecast_data_dir, args.session, args.fiches or REFERENCE_FICHES_VERSION)
    except (ValueError, FileNotFoundError) as exc:
        print(f"Rapport impossible : {exc}", file=sys.stderr)
        return 2
    out = Path(args.out) if args.out else settings.sciforecast_data_dir / "reports" / f"rapport-{args.session}.pdf"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(pdf)
    print(f"Rapport écrit : {out} ({len(pdf) // 1024} Ko)")
    return 0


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
            keywords=[k for k in args.keywords.split(",") if k.strip()],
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
    print(f"  Sans résumé : {s.stats.no_abstract} | sans citation : {s.stats.no_citation} | hors sujet : "
          f"{s.stats.off_topic} | arrêt : {s.stats.stop_reason}")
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
    if args.command == "ingest":
        return _ingest(args, settings)
    if args.command == "search":
        return _search(args, settings)
    if args.command == "fiches":
        return _fiches(args, settings)
    if args.command == "repair":
        return _repair(args, settings)
    if args.command == "synthesis":
        return _synthesis(args, settings)
    if args.command == "trends":
        return _trends(args, settings)
    if args.command == "keywords":
        return _keywords(args, settings)
    if args.command == "report":
        return _report(args, settings)
    if args.command == "backtest":
        return _backtest(settings)
    if args.command == "scenarios":
        return _scenarios(settings)
    if args.command == "networks":
        return _networks(args, settings)
    if args.command == "verify":
        return _verify(args, settings)
    if args.command == "paper-keywords":
        return _paper_keywords(args, settings)
    return _collect(args, settings)


def _profile(args: argparse.Namespace):
    from .topics import load_profile

    return load_profile(getattr(args, "topic", None))


def _open_index(settings: Settings):
    from .index.qdrant_index import open_index

    return open_index(settings.sciforecast_data_dir, settings.embedding_model, settings.sparse_model,
                      settings.qdrant_url)


def _search_index(settings: Settings):
    """Index pour la recherche seule (fiches) : rag-service s'il est configuré (aucun modèle chargé ici)."""
    if settings.rag_service_url:
        from .index.remote import RemoteIndex

        return RemoteIndex(settings.rag_service_url,
                           settings.internal_token.get_secret_value() if settings.internal_token else None)
    return _open_index(settings)


def _dense_embedder(settings: Settings):
    if settings.rag_service_url:
        from .index.remote import RemoteDense

        return RemoteDense(settings.rag_service_url,
                           settings.internal_token.get_secret_value() if settings.internal_token else None)
    from .index.qdrant_index import FastEmbedDense

    return FastEmbedDense(settings.embedding_model, settings.sciforecast_data_dir / "models")


def _paper_list(value: str) -> list[str]:
    """« W1,W2 » -> ["W1", "W2"] (doublons retirés), identifiants OpenAlex vérifiés."""
    import re

    from .models import PAPER_ID_PATTERN

    ids = list(dict.fromkeys(v.strip() for v in value.split(",") if v.strip()))
    bad = [v for v in ids if not re.match(PAPER_ID_PATTERN, v)]
    if bad or not ids:
        raise argparse.ArgumentTypeError(f"identifiants d'articles invalides : {bad or value!r}")
    return ids


def run_ingest(settings: Settings, session_id: str, limit: int | None = None, force: bool = False,
               should_stop=None, paper_ids: list[str] | None = None) -> int:
    from .documents.ingest import ingest_session, load_papers

    corpus = settings.sciforecast_data_dir / "corpus" / session_id
    if not (corpus / "papers.json").exists():
        print(f"Session introuvable : {corpus}", file=sys.stderr)
        return 2
    papers = sorted(load_papers(corpus), key=lambda p: p.rank)
    # Sélection : seulement ces articles ; ceux déjà ingérés sont gardés de toute façon.
    papers = [p for p in papers if p.openalex_id in set(paper_ids)] if paper_ids else papers[: limit]
    print(f"Ingestion {session_id} : résumés uniquement, aucun PDF téléchargé")
    if should_stop and should_stop():
        print(f"Ingestion {session_id} annulée avant traitement : travail déjà fait conservé")
        return 0
    index = _open_index(settings)
    stats = ingest_session(
        papers, settings.sciforecast_data_dir / "documents" / session_id,
        None, None, index, settings.download_max_mb, settings.chunk_chars, settings.chunk_overlap_chars,
        force=force, should_stop=should_stop, abstract_only=True,
    )
    if stats.get("cancelled"):
        print(f"Ingestion {session_id} annulée : {stats}")
    else:
        print(f"Ingestion {session_id} : {stats}")
    print(f"  Fragments dans l'index : {index.count()}")
    return 0


def _ingest(args: argparse.Namespace, settings: Settings) -> int:
    return run_ingest(settings, args.session, limit=args.limit, force=args.force, paper_ids=args.papers)


def _paper_keywords(args: argparse.Namespace, settings: Settings) -> int:
    """Complète les mots-clés OpenAlex des articles d'une session collectée avant l'ajout du champ. Seul le champ
    `keywords` de papers.json change ; un article en échec reste sans ce champ et sera redemandé au prochain essai."""
    import os
    import re

    from .connectors.openalex import OpenAlexError

    if not re.match(r"^\d{8}T\d{6}Z-[0-9a-f]{6}$", args.session):
        print(f"Identifiant de session invalide : {args.session!r}", file=sys.stderr)
        return 2
    path = settings.sciforecast_data_dir / "corpus" / args.session / "papers.json"
    if not path.exists():
        print(f"Session introuvable : {path.parent}", file=sys.stderr)
        return 2
    papers = json.loads(path.read_text(encoding="utf-8"))
    todo = [p["openalex_id"] for p in papers if args.force or "keywords" not in p]
    if not todo:
        print("Rien à faire : tous les articles ont déjà leurs mots-clés.")
        return 0
    found, failed = {}, 0
    with OpenAlexClient(
        base_url=settings.openalex_base_url,
        api_key=settings.openalex_api_key.get_secret_value() if settings.openalex_api_key else None,
        mailto=settings.openalex_mailto, timeout_s=settings.openalex_timeout_s,
        max_retries=settings.openalex_max_retries,
    ) as client:
        for pid in todo:
            try:
                found[pid] = client.get_keywords(pid)
            except OpenAlexError as exc:
                failed += 1
                print(f"  Mots-clés non obtenus pour {pid} : {exc}", file=sys.stderr)
    for p in papers:
        if p["openalex_id"] in found:
            p["keywords"] = found[p["openalex_id"]]
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(papers, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)
    print(f"Mots-clés complétés pour {len(found)} article(s) sur {len(todo)} (consultations gratuites)"
          + (f" ; {failed} échec(s), relancez la commande" if failed else ""))
    return 1 if failed else 0


def _search(args: argparse.Namespace, settings: Settings) -> int:
    index = _open_index(settings)
    for hit in index.search(args.query, limit=args.limit):
        c = hit.chunk
        loc = f"{c.section}" + (f", p.{c.page_start}" if c.page_start else "")
        print(f"[{hit.score:.3f}] {c.chunk_id} ({c.content_level}, {loc})\n    {c.text[:220]}...")
    return 0


def select_fiches(candidates: list[str], out, limit: int, force: bool = False, reverify: bool = False,
                  frozen: bool = False) -> list[str]:
    """Articles à traiter, dans l'ordre des candidats.
    `limit` compte les NOUVELLES fiches : chaque lancement passe aux articles suivants. Les fiches existantes
    dont la relecture a échoué sont reprises en plus. Session figée (auditée) : aucune nouvelle fiche."""
    from .analysis.fiche import Fiche

    exists = [pid for pid in candidates if (out / f"{pid}.json").exists()]
    if force:
        return candidates[:limit]
    if reverify or frozen:
        return exists
    retry = [pid for pid in exists
             if Fiche.model_validate_json((out / f"{pid}.json").read_text(encoding="utf-8")).critic_status != "done"]
    return retry + [pid for pid in candidates if pid not in set(exists)][:limit]


def _fiches(args: argparse.Namespace, settings: Settings) -> int:
    from .analysis.fiche import (
        PROMPT_VERSION, Fiche, generate_fiche, recritic, render_markdown, reverify, support_stats,
    )
    from .documents.ingest import load_chunks, load_documents, load_papers
    from .llm.client import LLMClient, LLMError

    data = settings.sciforecast_data_dir
    corpus = data / "corpus" / args.session
    docs_dir = data / "documents" / args.session
    if not (docs_dir / "chunks.jsonl").exists():
        print("Lancez d'abord : python -m sciforecast.cli ingest", file=sys.stderr)
        return 2
    if settings.llm_api_key is None and "localhost" not in settings.llm_base_url:
        print("GROQ_API_KEY (ou LLM_API_KEY) absente du fichier .env.", file=sys.stderr)
        return 2

    papers = {p.openalex_id: p for p in load_papers(corpus)}
    chunks = load_chunks(docs_dir)
    levels = {d.paper_id: d.content_level for d in load_documents(docs_dir)}
    candidates = sorted((pid for pid, parts in chunks.items() if pid in papers and levels.get(pid) == "abstract"
                         and parts and all(c.content_level == "abstract" for c in parts)),
                        key=lambda pid: papers[pid].rank)
    if args.papers:  # sélection de l'utilisateur pour une synthèse
        candidates = [pid for pid in candidates if pid in set(args.papers)]

    # Un dossier par version du prompt : les fiches d'une version auditée ne sont jamais écrasées.
    out = data / "fiches" / args.session / PROMPT_VERSION
    out.mkdir(parents=True, exist_ok=True)
    # --limit compte les NOUVELLES fiches : un nouveau lancement passe aux articles suivants. Les fiches
    # existantes sont seulement revues (relecture en échec à relancer, --reverify) ; --force les refait toutes.
    todo = select_fiches(candidates, out, args.limit, force=args.force, reverify=args.reverify,
                         frozen=args.session == PILOT_SESSION_ID)
    if not todo and args.papers and not args.reverify:
        # Sélection : toutes ses fiches existent déjà, ou les articles restants n'ont aucun texte.
        missing = [pid for pid in args.papers if not (out / f"{pid}.json").exists()]
        if missing:
            print(f"{len(missing)} article(s) sélectionné(s) sans fiche possible (aucun texte) : {', '.join(missing)}",
                  file=sys.stderr)
        else:
            print("Toutes les fiches des articles sélectionnés existent déjà.")
        return 0
    if not todo and not args.reverify and args.session != PILOT_SESSION_ID:
        # Rien à faire : on dit pourquoi au lieu d'annoncer un traitement « terminé » sans fiche.
        without = [pid for pid in papers if not (out / f"{pid}.json").exists()]
        no_text = [pid for pid in without if pid in levels and pid not in chunks]
        not_ingested = [pid for pid in without if pid not in levels]
        print(f"Aucune nouvelle fiche possible : {len(without)} article(s) de la session sans fiche, dont "
              f"{len(not_ingested)} non ingéré(s) (relancez l'ingestion avec un nombre d'articles plus grand) et "
              f"{len(no_text)} sans résumé exploitable (aucune fiche possible).",
              file=sys.stderr)
        return 3
    from . import progress

    report = progress.writer(data / "fiches" / args.session / progress.FILE)
    report({"step": "fiches", "state": "running", "done": 0, "total": len(todo), "failures": 0})
    index = _search_index(settings)
    kept_total = proposed_total = failures = 0
    key = settings.llm_api_key.get_secret_value() if settings.llm_api_key else None
    critic = (LLMClient(settings.llm_base_url, settings.llm_critic_model, key, settings.llm_timeout_s,
                        settings.llm_max_retries) if settings.llm_critic_model else None)
    with LLMClient(settings.llm_base_url, settings.llm_model, key,
                   settings.llm_timeout_s, settings.llm_max_retries) as llm:
        for i, pid in enumerate(todo, start=1):
            path = out / f"{pid}.json"
            if path.exists() and not args.force:
                fiche = Fiche.model_validate_json(path.read_text(encoding="utf-8"))
                if fiche.content_level != "abstract":
                    print("Ancienne fiche sur texte intégral : créez une session sur résumés.", file=sys.stderr)
                    return 2
                changed = False
                if args.reverify:
                    fiche, changed = reverify(fiche, chunks[pid]), True
                if critic and fiche.critic_status != "done":
                    try:
                        fiche, changed = recritic(fiche, critic), True
                    except (LLMError, ValueError) as exc:
                        print(f"[{i}/{len(todo)}] {pid} : relecture toujours en échec ({str(exc)[:120]})",
                              file=sys.stderr)
                if changed:
                    path.write_text(fiche.model_dump_json(indent=2), encoding="utf-8")
                    (out / f"{pid}.md").write_text(render_markdown(fiche), encoding="utf-8")
            elif args.reverify:
                continue
            else:
                try:
                    fiche = generate_fiche(papers[pid], chunks[pid], levels.get(pid, "abstract"), llm, index,
                                           critic=critic)
                except LLMError as exc:
                    failures += 1
                    print(f"[{i}/{len(todo)}] {pid} : ÉCHEC LLM ({exc})", file=sys.stderr)
                    report({"step": "fiches", "state": "running", "done": i, "total": len(todo),
                            "failures": failures, "current": pid})
                    continue
                if critic and fiche.critic_status == "done" and support_stats(fiche)[0] == 0 and fiche.unsupported:
                    from .analysis.repair import safe_repair

                    repaired, rep_err = safe_repair(fiche, chunks[pid], llm, critic)
                    if rep_err is None and support_stats(repaired)[0] > 0:
                        fiche = repaired
                path.write_text(fiche.model_dump_json(indent=2), encoding="utf-8")
                (out / f"{pid}.md").write_text(render_markdown(fiche), encoding="utf-8")
            kept, proposed = support_stats(fiche)
            kept_total += kept
            proposed_total += proposed
            report({"step": "fiches", "state": "running", "done": i, "total": len(todo), "failures": failures,
                    "current": pid})
            print(f"[{i}/{len(todo)}] {pid} ({fiche.content_level}, relecture {fiche.critic_status}) : "
                  f"{kept}/{proposed} affirmations conservées", flush=True)

    if critic:
        critic.close()
    report({"step": "fiches", "state": "done", "done": len(todo), "total": len(todo), "failures": failures})
    rate = kept_total / proposed_total if proposed_total else 0.0
    print(f"Fiches : {len(todo) - failures}/{len(todo)} | affirmations conservées : {kept_total}/{proposed_total} "
          f"({rate:.0%}) | dossier : {out}")
    return 0 if failures == 0 else 1


def _keep_previous_synthesis(out: Path) -> None:
    """Une nouvelle synthèse (autre sélection) ne détruit pas la précédente : elle passe dans history/."""
    if not (out / "synthesis.json").exists():
        return
    try:
        stamp = json.loads((out / "synthesis.json").read_text(encoding="utf-8"))["generated_at"]
    except (ValueError, KeyError):
        stamp = "inconnue"
    dest = out / "history" / "".join(ch if ch.isalnum() else "-" for ch in str(stamp))[:40]
    dest.mkdir(parents=True, exist_ok=True)
    for name in ("synthesis.json", "synthesis.md", "coverage.json"):
        if (out / name).exists():
            (out / name).replace(dest / name)


def _synthesis(args: argparse.Namespace, settings: Settings) -> int:
    from .config import REFERENCE_FICHES_VERSION
    from .llm.client import LLMClient, LLMError
    from .synthesis.claims import load_claims
    from .synthesis.cluster import content_text, find_duplicates
    from .synthesis.fusion import SYNTHESIS_PASSES, build_synthesis, coverage_trace, render_markdown, to_json

    data = settings.sciforecast_data_dir
    version = args.fiches or REFERENCE_FICHES_VERSION
    fiches_dir = data / "fiches" / args.session / version
    if not fiches_dir.exists():
        print(f"Fiches introuvables : {fiches_dir}", file=sys.stderr)
        return 2
    if settings.llm_api_key is None or not settings.llm_critic_model:
        print("GROQ_API_KEY et un modèle relecteur sont nécessaires.", file=sys.stderr)
        return 2
    from . import progress

    report = progress.writer(data / "synthesis" / args.session / progress.FILE)
    report({"step": "synthesis", "state": "running", "label": "doublons des affirmations", "done": 0, "total": 0})
    from .synthesis.quality import finalize
    records = json.loads((data / "corpus" / args.session / "papers.json").read_text(encoding="utf-8"))
    abstracts = {p["openalex_id"]: p["abstract"] for p in records if p.get("abstract") and not p.get("is_retracted")}
    claims = load_claims(fiches_dir, abstracts=abstracts)
    if not args.papers and len({c.paper_id for c in claims}) < 2:
        report({"step": "synthesis", "state": "failed", "label": "fiches insuffisantes", "done": 0, "total": 0})
        print("Synthèse impossible : il faut deux articles avec des affirmations conservées.", file=sys.stderr)
        return 2
    if args.papers:  # synthèse des seuls articles choisis
        claims = [c for c in claims if c.paper_id in set(args.papers)]
        found = {c.paper_id for c in claims}
        if len(found) < 2 or found != set(args.papers):
            report({"step": "synthesis", "state": "failed", "label": "sélection insuffisante", "done": 0, "total": 0})
            print(f"Synthèse impossible : {len(found)} article(s) sélectionné(s) sur {len(args.papers)} ont une "
                  "fiche relue avec citations retrouvées. Relancez les fiches manquantes : "
                  + ", ".join(sorted(set(args.papers) - found)), file=sys.stderr)
            return 2
    embedder = _dense_embedder(settings)
    duplicates = find_duplicates(claims, embedder.embed_documents([content_text(c.statement) for c in claims]))
    key = settings.llm_api_key.get_secret_value()
    try:
        with LLMClient(settings.llm_base_url, settings.llm_model, key, settings.llm_timeout_s,
                       settings.llm_max_retries) as llm, \
             LLMClient(settings.llm_base_url, settings.llm_critic_model, key, settings.llm_timeout_s,
                       settings.llm_max_retries) as critic:
            # synthesis-v4 : double relecture (Qwen puis le rédacteur), voir docs/J3/J3_regles_evaluation.md
            syn = build_synthesis(args.session, version, claims, duplicates, llm, critic, _profile(args),
                                  second_checker=llm,
                                  on_progress=lambda p: report({"step": "synthesis", "state": "running", **p}))
            finalize(syn, claims)
    except (LLMError, ValueError) as exc:
        report({"step": "synthesis", "state": "failed", "label": "interrompue", "done": 0, "total": 0})
        print(f"Synthèse interrompue : {str(exc)[:200]}", file=sys.stderr)
        return 1
    syn.selected_paper_ids = args.papers
    out = data / "synthesis" / args.session
    out.mkdir(parents=True, exist_ok=True)
    _keep_previous_synthesis(out)
    (out / "synthesis.json").write_text(to_json(syn), encoding="utf-8")
    trace = coverage_trace(syn, claims)
    (out / "coverage.json").write_text(json.dumps(trace, ensure_ascii=False, indent=1), encoding="utf-8")
    (out / "synthesis.md").write_text(render_markdown(syn, {c.claim_id: c for c in claims}, trace), encoding="utf-8")
    report({"step": "synthesis", "state": "done", "label": "terminée", "done": len(SYNTHESIS_PASSES),
            "total": len(SYNTHESIS_PASSES)})
    n_rel = Counter(r.kind for r in [r for t in syn.themes for r in t.relations] + syn.cross_relations)
    print(f"Synthèse : {len(syn.themes)} thèmes, {syn.papers_in_themes}/{syn.papers_total} articles, "
          f"relations {dict(n_rel)} (dont entre thèmes {len(syn.cross_relations)}), hors thèmes "
          f"{len(syn.unassigned_claim_ids)}, doublons {len(duplicates)}, articles cités "
          f"{sum(r['status'] == 'cité' for r in trace)}/{len(trace)}")
    for t in syn.themes:
        print(f"  - {t.theme.label} : {t.n_papers} articles, {len(t.theme.claim_ids)} affirmations, "
              f"{len(t.relations)} relations, {len(t.rejected)} éléments rejetés")
    print(f"  Dossier : {out}")
    return 0


def _trends(args: argparse.Namespace, settings: Settings) -> int:
    from datetime import date

    from .trends.strict import from_points
    from .trends.series import collect_series

    today = date.today()
    year_end = args.year_end or today.year
    with OpenAlexClient(
        base_url=settings.openalex_base_url,
        api_key=settings.openalex_api_key.get_secret_value() if settings.openalex_api_key else None,
        mailto=settings.openalex_mailto, timeout_s=settings.openalex_timeout_s,
        max_retries=settings.openalex_max_retries,
    ) as client:
        series = collect_series(client, args.year_start, year_end, today, _profile(args))

    if not series.complete_points():
        print("Aucune année complète dans la période : tendances impossibles.", file=sys.stderr)
        return 1
    out = Path(args.out_dir) if getattr(args, "out_dir", None) else settings.sciforecast_data_dir / "trends"
    out.mkdir(parents=True, exist_ok=True)
    raw = series.model_dump(mode="json")
    report = {"series": raw, **from_points(raw["points"], args.horizon)}
    (out / "trends.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")

    print(f"Série : {len(series.points)} années, coût {series.cost_usd:.4f} $")
    print(f"{'année':>5} {'xai':>7} {'xai∩IA':>7} {'IA':>8} {'part':>7} {'total Δ':>8}")
    for p in series.points:
        flag = (" incomplète" if not p.complete else "") + (" RUPTURE" if p.coverage_break else "")
        ch = f"{p.coverage_change:+.0%}" if p.coverage_change is not None else ""
        share = f"{p.share:.3%}" if p.share is not None else "-"
        print(f"{p.year:>5} {p.counts['xai']:>7} {p.counts['xai_in_ai']:>7} {p.counts['ai']:>8} {share:>7} {ch:>8}{flag}")
    print(report["chosen_reason"])
    for f in report["forecast"]:
        if f["year"] > today.year:
            print(f"  {f['year']} : part prévue {f['value']:.3%} ({f['model']})")
    for n in series.notes:
        print(f"  Note : {n}")
    return 0


def _keywords(args: argparse.Namespace, settings: Settings) -> int:
    from datetime import date

    from .trends.keywords import (
        compute_trends, declining, emerging, fetch_groups, periods_for, undecided,
    )

    result = {}
    with OpenAlexClient(
        base_url=settings.openalex_base_url,
        api_key=settings.openalex_api_key.get_secret_value() if settings.openalex_api_key else None,
        mailto=settings.openalex_mailto, timeout_s=settings.openalex_timeout_s,
        max_retries=settings.openalex_max_retries,
    ) as client:
        for dim, name in (("keywords.id", "keywords"), ("primary_topic.id", "topics")):
            profile = _profile(args)
            # Périodes ancrées sur la dernière année complète (2025 en 2026 : périodes du pilote J4).
            periods = [fetch_groups(client, dim, a, b, profile) for a, b in periods_for(date.today().year - 1)]
            # mots-clés qui reformulent la requête ; sujets OpenAlex identiques au sujet étudié
            exclude = set(profile.excluded_keywords) if name == "keywords" else set(profile.excluded_topics)
            trends = compute_trends(periods, 0, len(periods) - 1, exclude=exclude)
            groups = {"emerging": emerging(trends), "declining": declining(trends), "undecided": undecided(trends)}
            result[name] = {"periods": [p.model_dump() for p in periods],
                            **{k: [dict(t.model_dump(), status=t.status, growth=t.growth, decline=t.decline)
                                   for t in v] for k, v in groups.items()}}
            labels = [p.label for p in periods]
            print(f"=== {name} ({', '.join(f'{p.label}: {p.total} travaux' for p in periods)})")
            for title, key, attr in (("émergents", "emerging", "growth"), ("en recul", "declining", "decline"),
                                     ("indécidables (trop peu de données au départ)", "undecided", None)):
                print(f"  {title} ({labels[0]} -> {labels[-1]}) :")
                for t in groups[key][:12]:
                    v = getattr(t, attr) if attr else None
                    ratio = f"x{v:.2f}" if v else ("nouveau" if attr else f"{t.expected_start:.1f} attendus au départ")
                    shares = " -> ".join("—" if s is None else f"{s:.1%}" for s in t.shares.values())
                    print(f"    {t.label[:42]:<42} {shares}  {ratio}  [{t.status}]  n={t.end_count}")
    out = Path(args.out_dir) if getattr(args, "out_dir", None) else settings.sciforecast_data_dir / "trends"
    out.mkdir(parents=True, exist_ok=True)
    (out / "keywords.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0


def _repair(args: argparse.Namespace, settings: Settings) -> int:
    """Complète une version de fiches validée, sans la modifier : résultat dans --target (reprenable)."""
    from .analysis.fiche import Fiche, render_markdown, support_stats
    from .analysis.repair import safe_repair
    from .documents.ingest import load_chunks
    from .llm.client import LLMClient

    data = settings.sciforecast_data_dir
    src = data / "fiches" / args.session / args.source
    dst = data / "fiches" / args.session / args.target
    if not src.exists():
        print(f"Dossier source introuvable : {src}", file=sys.stderr)
        return 2
    if settings.llm_api_key is None or not settings.llm_critic_model:
        print("GROQ_API_KEY et un modèle relecteur sont nécessaires.", file=sys.stderr)
        return 2
    dst.mkdir(parents=True, exist_ok=True)
    chunks = load_chunks(data / "documents" / args.session)
    key = settings.llm_api_key.get_secret_value()
    paths = sorted(src.glob("*.json"))
    before = after = failures = 0
    with LLMClient(settings.llm_base_url, settings.llm_model, key, settings.llm_timeout_s,
                   settings.llm_max_retries) as writer, \
         LLMClient(settings.llm_base_url, settings.llm_critic_model, key, settings.llm_timeout_s,
                   settings.llm_max_retries) as critic:
        for i, path in enumerate(paths, start=1):
            fiche = Fiche.model_validate_json(path.read_text(encoding="utf-8"))
            out = dst / path.name
            if out.exists():
                repaired = Fiche.model_validate_json(out.read_text(encoding="utf-8"))
            else:
                repaired, err = safe_repair(fiche, chunks.get(fiche.paper_id, []), writer, critic)
                if err:
                    failures += 1
                    print(f"[{i}/{len(paths)}] {fiche.paper_id} : ÉCHEC ({err})", file=sys.stderr, flush=True)
                    continue
                out.write_text(repaired.model_dump_json(indent=2), encoding="utf-8")
                (dst / f"{fiche.paper_id}.md").write_text(render_markdown(repaired), encoding="utf-8")
            b, a = support_stats(fiche)[0], support_stats(repaired)[0]
            before += b
            after += a
            print(f"[{i}/{len(paths)}] {fiche.paper_id} : {b} -> {a} affirmations", flush=True)
    print(f"Complétude : {before} -> {after} affirmations | échecs : {failures} | dossier : {dst}")
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
