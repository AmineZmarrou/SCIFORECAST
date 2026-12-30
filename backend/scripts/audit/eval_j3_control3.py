"""Contrôle 3 de J3 : relations relevées par le relecteur, retrouvées ou non dans la synthèse.

Règle (docs/J3/J3_regles_evaluation.md) : même paire d'articles ; accord = les deux articles cités ensemble dans
une phrase conservée (synthèse, point partagé, lacune, apport) ; nuance/contradiction = une relation conservée
avec un article de chaque côté. On rapporte aussi le niveau affirmation (mêmes identifiants).
Usage : python scripts/audit/eval_j3_control3.py [run=run3]
"""
import json
import sys

from sciforecast.config import PILOT_SESSION_ID, REPO_ROOT

RELEVES = [
    ("accord", "W2947686205#09", "W3036453007#08"),
    ("accord", "W3144635834#02", "W4288078256#02"),
    ("nuance", "W3123487819#02", "W2995523160#06"),
    ("nuance", "W3123487819#02", "W4399433746#02"),
    ("nuance", "W4399433746#02", "W3036453007#01"),
]
RELEVES_RUN4 = [  # docs/J3/J3_controle3_releves_run4.md (échantillon graine 67)
    ("accord", "W2995523160#03", "W3123487819#04"),
    ("accord", "W3036453007#09", "W3123487819#04"),
    ("nuance", "W4379382625#11", "W4385059984#07"),
    ("nuance", "W4379382625#09", "W4400135851#06"),
    ("nuance", "W4220941667#03", "W4399433746#05"),
]
RELEVES_CORPUS2 = [  # docs/J3/J3_controle3_releves_corpus2.md (échantillon graine 83, session federated learning)
    ("accord", "W2978648093#05", "W4389990166#02"),
    ("accord", "W3111919937#08", "W3140753276#06"),
    ("nuance", "W2978648093#05", "W3016632787#03"),
    ("nuance", "W3016560828#02", "W4389990166#02"),
    ("nuance", "W3106378891#01", "W4389990166#02"),
]
RELEVES_CORPUS3 = [  # docs/J3/J3_controle3_releves_corpus3.md (échantillon graine 97, GNN et médicaments)
    ("accord", "W4391335127#04", "W4413224864#04"),
    ("accord", "W4388042006#04", "W4406017182#03"),
    ("accord", "W3188579603#02", "W4379538713#02"),
    ("nuance", "W4379538713#02", "W4388042006#04"),
]
run = sys.argv[1] if len(sys.argv) > 1 else "run3"
session = PILOT_SESSION_ID
if run == "corpus3":
    RELEVES, session, run = RELEVES_CORPUS3, "20261214T104545Z-706fe8", "run1"
if run == "run4":
    RELEVES = RELEVES_RUN4
elif run == "corpus2":
    RELEVES, session, run = RELEVES_CORPUS2, "20261212T115445Z-9a5dd8", "run1"
s = json.loads((REPO_ROOT / "data" / "synthesis" / session / run / "synthesis.json").read_text("utf-8"))
paper = lambda i: i.split("#")[0]  # noqa: E731
sentences = [x["claim_ids"] for t in s["themes"] for k in ("summary", "shared_points", "gaps", "contributions")
             for x in t.get(k) or []]
relations = [r for t in s["themes"] for r in t["relations"]] + list(s.get("cross_relations") or [])

print(f"Synthèse {run} ({s['version']})")
found = 0
for kind, a, b in RELEVES:
    if kind == "accord":
        hits = [ids for ids in sentences if {paper(a), paper(b)} <= {paper(i) for i in ids}]
        exact = [ids for ids in hits if a in ids and b in ids]
        label = ""
    else:
        hits = [r for r in relations if (paper(a) in map(paper, r["side_a"]) and paper(b) in map(paper, r["side_b"]))
                or (paper(b) in map(paper, r["side_a"]) and paper(a) in map(paper, r["side_b"]))]
        exact = [r for r in hits if {a, b} <= set(r["side_a"]) | set(r["side_b"])]
        label = " ; étiquettes : " + ", ".join(sorted({r["kind"] for r in hits})) if hits else ""
    found += bool(hits)
    print(f"{kind:7} {a} / {b} : {'RETROUVÉE' if hits else 'omise'} "
          f"(paire d'articles : {len(hits)}, mêmes affirmations : {len(exact)}){label}")
print(f"Relevées : {len(RELEVES)} | retrouvées : {found} | omises : {len(RELEVES) - found}")
