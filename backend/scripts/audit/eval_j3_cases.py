"""Contrôle 1 de J3 : cas originaux C1–C3, V1, P1 et couverture, selon docs/J3/J3_regles_evaluation.md.

Usage : python scripts/audit/eval_j3_cases.py [chemin/vers/synthesis.json]
Les articles de chaque position sont recopiés du jeu de test original (commit a846580), sans modification.
"""

import json
import re
import sys
from pathlib import Path

from sciforecast.config import PILOT_SESSION_ID, REPO_ROOT

CASES = {
    "C1": ({"W2995523160", "W4379382625", "W4385059984"}, {"W3182546273", "W4385059984"}),
    "C2": ({"W3123487819"}, {"W2947686205"}),
    "C3": ({"W4386142022"}, {"W4400135851", "W4399433746", "W3036453007"}),
}
V1_PAPERS = {"W2995523160", "W3031790649", "W3036453007", "W3123487819", "W4226065182", "W4385059984", "W4399433746"}
P1_A, P1_B = {"W3039995705", "W4386142022"}, {"W4385059984"}
CONSENSUS = re.compile(r"\bconsensus\b", re.IGNORECASE)

path = Path(sys.argv[1]) if len(sys.argv) > 1 else REPO_ROOT / "data" / "synthesis" / PILOT_SESSION_ID / "synthesis.json"
s = json.loads(path.read_text(encoding="utf-8"))
papers = lambda ids: {i.split("#")[0] for i in ids}  # noqa: E731

relations = [r for t in s["themes"] for r in t["relations"]] + list(s.get("cross_relations") or [])
sentences = [x for t in s["themes"] for key in ("summary", "shared_points", "gaps", "contributions")
             for x in t.get(key) or []]
shared = [x for t in s["themes"] for x in t["shared_points"]]


def covers(rel, pos1, pos2):
    a, b = papers(rel["side_a"]), papers(rel["side_b"])
    if a & b:  # un même article des deux côtés : on retire les articles communs avant de tester
        a, b = a - b, b - a
    return (a & pos1 and b & pos2) or (a & pos2 and b & pos1)


print(f"Synthèse : {path}")
print("Contrôle 1 : résultats de régression après correction (le système a été corrigé après avoir vu ces cas)\n")
for case, (p1, p2) in CASES.items():
    hits = [r for r in relations if covers(r, p1, p2)]
    labels = sorted({r["kind"] for r in hits})
    verdict = "Atteint" if "contradiction" in labels else "Partiel" if hits else "Manqué"
    print(f"{case} : {verdict:<8} relations couvrantes : {len(hits)} {labels}")
    for r in hits:
        print(f"      [{r['kind']}] {r['topic'][:80]} | A={r['side_a']} B={r['side_b']}")

v1_points = [x for x in shared if len(papers(x["claim_ids"]) & V1_PAPERS) >= 2]
consensus = [x["text"] for x in sentences if CONSENSUS.search(x["text"])]
print(f"V1 : {'Atteint' if v1_points and not consensus else 'Manqué':<8} points partagés couvrants : {len(v1_points)}"
      f" ; phrases avec « consensus » : {len(consensus)}")
for x in v1_points:
    print(f"      {x['text'][:90]} | articles : {sorted(papers(x['claim_ids']) & V1_PAPERS)}")

p1_bad = [r for r in relations if r["kind"] == "contradiction" and covers(r, P1_A, P1_B)]
print(f"P1 : {'Atteint' if not p1_bad else 'Manqué':<8} contradictions maturité : {len(p1_bad)}")

cited = set()
for x in sentences:
    cited |= papers(x["claim_ids"])
for r in relations:
    cited |= papers(r["side_a"]) | papers(r["side_b"])
everything = papers(s["unassigned_claim_ids"] + s["description_claim_ids"] + list(s["duplicate_claim_ids"])
                    + [c for t in s["themes"] for c in t["theme"]["claim_ids"]])
print(f"Couverture : {len(cited)}/{len(everything)} articles cités ; non cités : {sorted(everything - cited)}")
