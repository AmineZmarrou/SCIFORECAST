import json, random, sys
from sciforecast.config import REPO_ROOT
from sciforecast.synthesis.claims import load_claims
from sciforecast.synthesis.fusion import nuance_violation
sid = "20261212T115445Z-9a5dd8"
s = json.loads((REPO_ROOT/"data/synthesis"/sid/"run1/synthesis.json").read_text("utf-8"))
by = {c.claim_id: c for c in load_claims(REPO_ROOT/"data/fiches"/sid/"fiche-v4")}
items = []
for t in s["themes"]:
    for key, label in (("summary","synthèse"),("shared_points","point partagé"),("gaps","lacune"),("contributions","apport d'article")):
        items += [(label, t["theme"]["label"], x) for x in t.get(key) or []]
    items += [("relation", t["theme"]["label"], r) for r in t["relations"]]
items += [("relation", "entre thèmes", r) for r in s.get("cross_relations") or []]
rng = random.Random(89); must = []
for kind in ("point partagé","relation"):
    pool = [i for i in items if i[0] == kind]
    if pool: must.append(rng.choice(pool))
rest = [i for i in items if i not in must]
sample = must + rng.sample(rest, min(20 - len(must), len(rest))); rng.shuffle(sample)
H = "O O O P O O O P O O O P O P O O O O O P".split()
tab = {}
for n, ((k, _, x), h) in enumerate(zip(sample, H), 1):
    if k == "relation":
        text, ids = f"{x['topic']}: {x['explanation']}", x["side_a"] + x["side_b"]
    else:
        text, ids = x["text"], x["claim_ids"]
    why = nuance_violation(text, [by[i].statement for i in ids])
    tab[(h, why is None)] = tab.get((h, why is None), 0) + 1
    print(n, k, "humain", h, "| v5", "garde" if why is None else "REJETTE : " + why)
print("PARTIEL rejetés", tab.get(("P", False), 0), "/5 | OUI gardés", tab.get(("O", True), 0), "/15")
