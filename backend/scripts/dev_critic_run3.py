"""Mesure de développement (non probante) : le relecteur de synthesis-v4 sur les 20 éléments du contrôle 2 du
run 3, comparé aux verdicts reçus (docs/J3/J3_controle2_run3.md). Ces éléments ont inspiré les corrections : le
résultat vérifie le code, il ne valide rien. Même tirage que make_fidelity_grid.py (run3, graine 59).
"""
import json
import random

from sciforecast.config import PILOT_SESSION_ID, REFERENCE_FICHES_VERSION, REPO_ROOT, get_settings
from sciforecast.llm.client import LLMClient
from sciforecast.synthesis.claims import load_claims
from sciforecast.synthesis.fusion import Relation, Sentence, check_sentences, validate_relations

HUMAN = "P O P P O O P O P O O P O O O O O P P O".split()  # contrôle 2 du run 3, dans l'ordre de la grille

base = REPO_ROOT / "data" / "synthesis" / PILOT_SESSION_ID / "run3"
s = json.loads((base / "synthesis.json").read_text(encoding="utf-8"))
by_id = {c.claim_id: c for c in load_claims(REPO_ROOT / "data" / "fiches" / PILOT_SESSION_ID / REFERENCE_FICHES_VERSION)}
items = []
for t in s["themes"]:
    for key, label in (("summary", "synthèse"), ("shared_points", "point partagé"), ("gaps", "lacune"),
                       ("contributions", "apport d'article")):
        items += [(label, t["theme"]["label"], x) for x in t.get(key) or []]
    items += [("relation", t["theme"]["label"], r) for r in t["relations"]]
items += [("relation", "entre thèmes", r) for r in s.get("cross_relations") or []]
rng = random.Random(59)
must = []
for kind in ("point partagé", "relation"):
    pool = [i for i in items if i[0] == kind]
    if pool:
        must.append(rng.choice(pool))
rest = [i for i in items if i not in must]
sample = must + rng.sample(rest, min(20 - len(must), len(rest)))
rng.shuffle(sample)
assert [k for k, _, _ in sample] == json.loads((REPO_ROOT / "data" / "audit" / "J3_fidelite_run3.json")
                                              .read_text(encoding="utf-8"))["kinds"], "tirage différent de la grille"

import os
import sys

st = get_settings()
model = sys.argv[1] if len(sys.argv) > 1 else st.llm_critic_model  # essai d'un second relecteur
critic = LLMClient(st.llm_base_url, model, st.llm_api_key.get_secret_value(), st.llm_timeout_s, st.llm_max_retries)
print("relecteur :", model)
sentences, relations = [], []
for kind, _, x in sample:
    if kind == "relation":
        r = Relation(**{k: x[k] for k in ("kind", "topic", "side_a", "side_b", "explanation", "conditions", "origin")})
        relations.append(r)
        sentences.append(Sentence(text=f"{r.topic}: {r.explanation}", claim_ids=r.side_a + r.side_b))
    else:
        sentences.append(Sentence(text=x["text"], claim_ids=x["claim_ids"]))
check_sentences(sentences, by_id, critic)
validate_relations(relations, by_id, critic)
critic.close()

rel = iter(relations)
table = {("O", True): 0, ("O", False): 0, ("P", True): 0, ("P", False): 0}
for n, ((kind, _, _), sent, h) in enumerate(zip(sample, sentences, HUMAN), start=1):
    keep = sent.check == "supported"
    note = ""
    if kind == "relation":
        r = next(rel)
        keep = keep and r.validation in ("contradiction", "nuance")
        note = f" relation={r.validation}"
    table[(h, keep)] += 1
    print(f"{n:2} {kind:14} relecteur={'OUI' if h == 'O' else 'PARTIEL':7} v4={'gardé' if keep else 'rejeté':7} "
          f"({sent.check}){note}")
out = REPO_ROOT / "data" / "audit" / f"dev_critic_{model.replace('/', '_')}.json"
rel = iter(relations)
out.write_text(json.dumps([s_.check == "supported" and (k != "relation" or next(rel).validation != "compatible")
                           for (k, _, _), s_ in zip(sample, sentences)]), encoding="utf-8")
print(f"\nPARTIEL rejetés : {table[('P', False)]}/8 | OUI gardés : {table[('O', True)]}/12")
print(f"Si seuls les éléments gardés restaient : {table[('O', True)]} OUI sur {table[('O', True)] + table[('P', True)]}")
