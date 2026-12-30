"""Résumé lisible d'une synthèse produite (thèmes, relations, rejets).

Usage : python scripts/audit/summarize_synthesis.py
"""

import collections
import json

from sciforecast.config import PILOT_SESSION_ID, REPO_ROOT

path = REPO_ROOT / "data" / "synthesis" / PILOT_SESSION_ID / "synthesis.json"
s = json.loads(path.read_text(encoding="utf-8"))
print(f"articles : {s['papers_in_themes']}/{s['papers_total']} | hors thèmes : {len(s['unassigned_claim_ids'])} | "
      f"descriptions : {len(s['description_claim_ids'])} | doublons : {len(s['duplicate_claim_ids'])}")
print("tokens :", {k: v.get("total_tokens") for k, v in s["usage"].items()})
for t in s["themes"]:
    th = t["theme"]
    print(f"\n## {th['label']} | {t['n_papers']} articles, {len(th['claim_ids'])} affirmations, types {t['evidence']}")
    print(f"   affirmations : {', '.join(th['claim_ids'])}")
    for r in t["relations"]:
        print(f"   [{r['kind']}] {r['topic']} | A={r['side_a']} B={r['side_b']}")
        print(f"      conditions : {r['conditions'][:160]}")
        print(f"      validation : {(r['validator_note'] or '')[:140]}")
    rej = collections.Counter(x["reason"].split(" :")[0].split(" —")[0] for x in t["rejected"])
    if rej:
        print("   rejets :", dict(rej))
