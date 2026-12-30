"""Contrôle 3 de J3 : échantillon aveugle d'affirmations sources, tiré AVANT le run évalué.

Usage : python scripts/audit/make_blind_sample.py [graine=41] [taille=24] [run] [session=pilote] [fiches=référence]
Sortie : data/audit/J3_aveugle_sources.md et J3_aveugle_sources.json (hors Git : extraits d'articles).
Règle (docs/J3/J3_regles_evaluation.md) : affirmations de contenu, hors descriptions et doublons, au plus 2 par
article, réparties sur le plus grand nombre d'articles possible.
"""

import json
import random
import sys
from collections import defaultdict

from sciforecast.config import PILOT_SESSION_ID, REFERENCE_FICHES_VERSION, REPO_ROOT, get_settings
from sciforecast.index.qdrant_index import FastEmbedDense
from sciforecast.synthesis.claims import load_claims
from sciforecast.synthesis.cluster import content_text, find_duplicates

seed = int(sys.argv[1]) if len(sys.argv) > 1 else 41
size = int(sys.argv[2]) if len(sys.argv) > 2 else 24
run = sys.argv[3] if len(sys.argv) > 3 else "run 2"  # run évalué ; à partir du run 4, fichier distinct
tag = "" if run == "run 2" else "_" + run.replace(" ", "")
session = sys.argv[4] if len(sys.argv) > 4 else PILOT_SESSION_ID
version = sys.argv[5] if len(sys.argv) > 5 else REFERENCE_FICHES_VERSION
s = get_settings()
claims = load_claims(s.sciforecast_data_dir / "fiches" / session / version)
emb = FastEmbedDense(s.embedding_model, s.sciforecast_data_dir / "models")
dup = find_duplicates(claims, emb.embed_documents([content_text(c.statement) for c in claims]))
# Les affirmations des échantillons précédents ont été vues avec la synthèse : elles sont exclues.
seen: set[str] = set()
for f in (REPO_ROOT / "data" / "audit").glob("J3_aveugle_sources*.json"):
    if f.name != f"J3_aveugle_sources{tag}.json":
        seen |= set(json.loads(f.read_text(encoding="utf-8"))["claim_ids"])
pool = [c for c in claims if c.kind != "description" and c.claim_id not in dup and c.claim_id not in seen]

rng = random.Random(seed)
by_paper = defaultdict(list)
for c in pool:
    by_paper[c.paper_id].append(c)
for v in by_paper.values():
    rng.shuffle(v)
papers = sorted(by_paper)
rng.shuffle(papers)
sample = []
for round_ in range(2):  # 1re passe : une par article ; 2e passe : une deuxième
    for p in papers:
        if len(sample) < size and len(by_paper[p]) > round_:
            sample.append(by_paper[p][round_])
sample.sort(key=lambda c: c.claim_id)

out = REPO_ROOT / "data" / "audit"
out.mkdir(parents=True, exist_ok=True)
(out / f"J3_aveugle_sources{tag}.json").write_text(json.dumps(
    {"seed": seed, "size": len(sample), "run": run, "excluded_seen": len(seen),
     "claim_ids": [c.claim_id for c in sample]}, indent=1), encoding="utf-8")
lines = [
    "# Contrôle 3 de J3 : relations entre affirmations, en aveugle",
    "",
    f"Graine {seed} ; {len(sample)} affirmations de {len({c.paper_id for c in sample})} articles, tirées avant le {run}"
    + (f" ; {len(seen)} affirmations déjà vues exclues." if seen else "."),
    "",
    f"**À faire seul, sans IA, avant d'ouvrir la synthèse du {run}.** Lisez les affirmations, puis notez les relations que vous",
    "voyez entre elles, chacune sur une ligne :",
    "",
    "```",
    "ACCORD       W…#.. , W…#..   (motif court)",
    "NUANCE       W…#.. / W…#..   (désaccord conditionnel : domaine, modèle, type de preuve…)",
    "CONTRADICTION W…#.. / W…#..   (ne peuvent pas être vraies dans les mêmes conditions)",
    "```",
    "",
    "Seules les relations entre articles différents comptent. Vous n'êtes pas obligé de trouver des relations",
    "pour chaque affirmation.",
    "",
]
for c in sample:
    lines += [f"## {c.claim_id} — {c.kind} ({c.year})", f"*{c.title}*", "", f"**Affirmation :** {c.statement}", "",
              "**Citation(s) :** " + " ; ".join(f"« {q} »" for q in c.quotes), ""]
(out / f"J3_aveugle_sources{tag}.md").write_text("\n".join(lines), encoding="utf-8")
print(f"{len(sample)} affirmations, {len({c.paper_id for c in sample})} articles -> {out / f'J3_aveugle_sources{tag}.md'}")
