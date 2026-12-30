"""Contrôle 2 de J3 : grille de fidélité (sortie vers sources), verdicts du relecteur masqués.

Usage : python scripts/audit/make_fidelity_grid.py [run=run2] [graine=53] [taille=20] [session=pilote] [fiches=référence] [échantillon aveugle]
Règle (docs/J3/J3_regles_evaluation.md) : 20 éléments tirés au hasard parmi les éléments conservés (phrases de
synthèse, points partagés, lacunes, relations) ; points partagés et relations tous deux représentés.
Sortie : data/audit/J3_fidelite_<run>.md (hors Git : extraits d'articles).
"""

import json
import random
import sys

from sciforecast.config import PILOT_SESSION_ID, REFERENCE_FICHES_VERSION, REPO_ROOT
from sciforecast.synthesis.claims import load_claims

run = sys.argv[1] if len(sys.argv) > 1 else "run2"
seed = int(sys.argv[2]) if len(sys.argv) > 2 else 53
size = int(sys.argv[3]) if len(sys.argv) > 3 else 20
session = sys.argv[4] if len(sys.argv) > 4 else PILOT_SESSION_ID
version = sys.argv[5] if len(sys.argv) > 5 else REFERENCE_FICHES_VERSION
blind_name = sys.argv[6] if len(sys.argv) > 6 else None
base = REPO_ROOT / "data" / "synthesis" / session / run
s = json.loads((base / "synthesis.json").read_text(encoding="utf-8"))
by_id = {c.claim_id: c for c in load_claims(REPO_ROOT / "data" / "fiches" / session / version)}

items = []
for t in s["themes"]:
    for key, label in (("summary", "synthèse"), ("shared_points", "point partagé"), ("gaps", "lacune"),
                       ("contributions", "apport d'article")):
        items += [(label, t["theme"]["label"], x) for x in t.get(key) or []]
    items += [("relation", t["theme"]["label"], r) for r in t["relations"]]
items += [("relation", "entre thèmes", r) for r in s.get("cross_relations") or []]

rng = random.Random(seed)
must = []
for kind in ("point partagé", "relation"):
    pool = [i for i in items if i[0] == kind]
    if pool:
        must.append(rng.choice(pool))
rest = [i for i in items if i not in must]
sample = must + rng.sample(rest, min(size - len(must), len(rest)))
rng.shuffle(sample)


def claim_block(cid: str) -> list[str]:
    c = by_id[cid]
    return [f"- `{cid}` — {c.kind}, {c.year}, *{c.title[:90]}*",
            f"  - Affirmation : {c.statement}",
            "  - Citation(s) : " + " ; ".join(f"« {q} »" for q in c.quotes)]


lines = [
    "# Contrôle 2 de J3 : fidélité de la synthèse (sortie vers sources)",
    "",
    f"Synthèse `{run}`, graine {seed} ; {len(sample)} éléments sur {len(items)} conservés. "
    "Les verdicts du relecteur automatique sont masqués.",
    "",
    "Pour chaque élément : **OUI** (soutenu par les affirmations citées), **PARTIEL** (attribution, force ou",
    "portée modifiée), **NON** (non soutenu). Pour une relation, indiquez aussi l'étiquette que vous retenez :",
    "contradiction, nuance ou compatible.",
    "",
    "**À ouvrir seulement après avoir rendu le contrôle 3 (`"
    + (blind_name or ("J3_aveugle_sources.md" if run in ("run2", "run3") else f"J3_aveugle_sources_{run}.md"))
    + "`). À faire seul, sans IA.**",
    "",
]
for n, (kind, theme, x) in enumerate(sample, start=1):
    lines += [f"## {n}. {kind} — thème « {theme} »", ""]
    if kind == "relation":
        lines += [f"**Relation proposée :** {x['kind']} — {x['topic']}", "", f"**Explication :** {x['explanation']}", "",
                  f"**Conditions de comparabilité :** {x['conditions'] or 'non précisées'}", "", "**Côté A**", ""]
        for cid in x["side_a"]:
            lines += claim_block(cid)
        lines += ["", "**Côté B**", ""]
        for cid in x["side_b"]:
            lines += claim_block(cid)
        lines += ["", "**Verdict :** ____  **Étiquette retenue :** ____  **Remarque :**", ""]
    else:
        lines += [f"**Phrase :** {x['text']}", "", "**Affirmations citées**", ""]
        for cid in x["claim_ids"]:
            lines += claim_block(cid)
        lines += ["", "**Verdict :** ____  **Remarque :**", ""]
out = REPO_ROOT / "data" / "audit" / f"J3_fidelite_{run}.md"
out.write_text("\n".join(lines), encoding="utf-8")
(out.with_suffix(".json")).write_text(json.dumps({"run": run, "seed": seed, "size": len(sample),
                                                   "kinds": [k for k, _, _ in sample]}, indent=1), encoding="utf-8")
print(f"{len(sample)} éléments -> {out}")
