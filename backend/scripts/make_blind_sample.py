"""Contrôle 3 de J3 : échantillon aveugle d'affirmations sources, tiré AVANT le run évalué.

Usage : python scripts/make_blind_sample.py [graine=41] [taille=24]
Sortie : data/audit/J3_aveugle_sources.md et J3_aveugle_sources.json (hors Git : extraits d'articles).
Règle (docs/J3_regles_evaluation.md) : affirmations de contenu, hors descriptions et doublons, au plus 2 par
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
s = get_settings()
claims = load_claims(s.sciforecast_data_dir / "fiches" / PILOT_SESSION_ID / REFERENCE_FICHES_VERSION)
emb = FastEmbedDense(s.embedding_model, s.sciforecast_data_dir / "models")
dup = find_duplicates(claims, emb.embed_documents([content_text(c.statement) for c in claims]))
pool = [c for c in claims if c.kind != "description" and c.claim_id not in dup]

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
(out / "J3_aveugle_sources.json").write_text(json.dumps(
    {"seed": seed, "size": len(sample), "claim_ids": [c.claim_id for c in sample]}, indent=1), encoding="utf-8")
lines = [
    "# Contrôle 3 de J3 : relations entre affirmations, en aveugle",
    "",
    f"Graine {seed} ; {len(sample)} affirmations de {len({c.paper_id for c in sample})} articles, tirées avant le run 2.",
    "",
    "**À faire avant d'ouvrir la synthèse du run 2.** Lisez les affirmations, puis notez les relations que vous",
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
(out / "J3_aveugle_sources.md").write_text("\n".join(lines), encoding="utf-8")
print(f"{len(sample)} affirmations, {len({c.paper_id for c in sample})} articles -> {out / 'J3_aveugle_sources.md'}")
