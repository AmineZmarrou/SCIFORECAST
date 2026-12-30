"""Recette locale après le test navigateur. Arguments : session et PDF téléchargé."""
import argparse
import json
from pathlib import Path

import pymupdf

from sciforecast.analysis.fiche import Fiche
from sciforecast.api.store import check_session_id
from sciforecast.documents.ingest import load_chunks
from sciforecast.synthesis.fusion import Synthesis, cited_claim_ids
from sciforecast.verify.support import check_fiche


def require(condition, message):
    if not condition:
        raise ValueError(message)


def normalize(text):
    return " ".join(text.casefold().split())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("session")
    parser.add_argument("pdf", type=Path)
    parser.add_argument("--data", type=Path, default=Path(__file__).resolve().parents[2] / "data")
    args = parser.parse_args()
    sid, data = args.session, args.data
    check_session_id(sid)
    syn = Synthesis.model_validate_json((data / "synthesis" / sid / "synthesis.json").read_text("utf-8"))
    require(syn.session_id == sid and syn.themes, "Synthèse absente ou session incohérente")
    chunks = load_chunks(data / "documents" / sid)
    cited = cited_claim_ids(syn)
    papers = {cid.split("#")[0] for cid in cited}
    require(len(papers) >= 2, "Moins de deux articles cités")
    with pymupdf.open(args.pdf) as pdf:
        pages = [normalize(page.get_text()) for page in pdf]
    text = " ".join(pages)
    require(pages and all(pages), "PDF vide ou page sans texte")
    checked = set()
    for path in (data / "fiches" / sid / syn.fiches_version).glob("W*.json"):
        if path.stem not in papers:
            continue
        fiche = Fiche.model_validate_json(path.read_text("utf-8"))
        require(fiche.content_level == "abstract" and all(
            c.content_level == "abstract" for c in chunks[fiche.paper_id]
        ), f"Source autre que le résumé pour {path.stem}")
        rows = check_fiche(fiche, chunks[fiche.paper_id])
        require(rows and all(r["problem"] is None for r in rows), f"Citations invalides pour {path.stem}")
        checked.update(r["claim_id"] for r in rows)
        require(normalize(fiche.title) in text, f"Titre absent du PDF pour {path.stem}")
        if fiche.content_level == "abstract":
            require("résumé seul" in text, "Limitation au résumé non signalée")
    require(cited <= checked, f"Références inconnues : {cited - checked}")
    for t in syn.themes:
        require(normalize(t.theme.label) in text, f"Thème absent du PDF : {t.theme.label}")
    trends = json.loads((data / "trends" / sid / "trends.json").read_text("utf-8"))
    require(trends["forecast"] and all(str(p["year"]) in text for p in trends["forecast"]),
            "Années prévisionnelles absentes du rapport")
    print(f"{len(pages)} pages, {len(papers)} articles cités, {len(checked)} affirmations contrôlées, "
          f"{len(cited)} références distinctes, {len(syn.themes)} thèmes.")


if __name__ == "__main__":
    main()
