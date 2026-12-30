"""Vérification indépendante du critère T01 sur un corpus exporté.

Usage : python scripts/trends/check_t01.py ../data/corpus/<id_session>
Relit les fichiers produits (et non les objets en mémoire) et contrôle :
- 100 % des années dans la plage demandée ;
- aucun DOI en double ;
- un statut d'accès valide pour chaque article ;
- aucun travail rétracté/retiré (is_pulled) dans le corpus retenu.
"""

import json
import sys
from collections import Counter
from pathlib import Path

VALID_ACCESS = {"full_text", "abstract_only", "metadata_only", "retrieval_failed"}


def check(folder: Path) -> bool:
    session = json.loads((folder / "session.json").read_text(encoding="utf-8"))
    papers = json.loads((folder / "papers.json").read_text(encoding="utf-8"))
    dups = json.loads((folder / "duplicates.json").read_text(encoding="utf-8"))
    f = session["filters"]
    lo, hi = f["year_start"], f["year_end"]

    out_of_range = [p["openalex_id"] for p in papers if not lo <= p["publication_year"] <= hi]
    doi_counts = Counter(p["doi"] for p in papers if p["doi"])
    dup_dois = [d for d, n in doi_counts.items() if n > 1]
    bad_access = [p["openalex_id"] for p in papers if p["access_status"] not in VALID_ACCESS]
    pulled = [p["openalex_id"] for p in papers if p.get("is_pulled")]

    checks = {
        f"années dans {lo}-{hi}": not out_of_range,
        "aucun DOI en double": not dup_dois,
        "statut d'accès pour chaque article": not bad_access,
        "aucun travail retiré retenu": not pulled,
    }
    print(f"Session {session['id']} ({session['status']}) : {len(papers)} articles")
    for name, ok in checks.items():
        print(f"  [{'OK' if ok else 'ÉCHEC'}] {name}")
    print(f"  Accès : {dict(Counter(p['access_status'] for p in papers))}")
    print(f"  Années : {dict(sorted(Counter(p['publication_year'] for p in papers).items()))}")
    print(f"  Sans DOI : {sum(1 for p in papers if not p['doi'])} | rétractés conservés (non retirés) : "
          f"{sum(1 for p in papers if p['is_retracted'])}")
    by_id = {p["openalex_id"]: p for p in papers}
    for d in dups:
        kept = by_id.get(d["kept_id"], {})
        print(f"  Doublon ({d['reason']}) : {d['removed_id']} -> {d['kept_id']} « {kept.get('title', '?')[:70]} »")
    return all(checks.values())


if __name__ == "__main__":
    results = [check(Path(arg)) for arg in sys.argv[1:]]
    sys.exit(0 if results and all(results) else 1)
