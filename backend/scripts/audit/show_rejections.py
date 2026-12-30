"""Détail des éléments rejetés d'une synthèse (relations surtout).

Usage : python scripts/audit/show_rejections.py
"""

import json

from sciforecast.config import PILOT_SESSION_ID, REPO_ROOT

s = json.loads((REPO_ROOT / "data" / "synthesis" / PILOT_SESSION_ID / "synthesis.json").read_text(encoding="utf-8"))
for t in s["themes"]:
    for x in t["rejected"]:
        it = x["item"]
        what = it.get("topic") or it.get("text") or ""
        sides = f" A={it.get('side_a')} B={it.get('side_b')}" if "side_a" in it else ""
        print(f"[{t['theme']['label'][:30]}] {x['reason'][:150]}\n    {it.get('kind', it.get('section', ''))}: {what[:120]}{sides}")
print("\nhors thèmes :", ", ".join(s["unassigned_claim_ids"]))
