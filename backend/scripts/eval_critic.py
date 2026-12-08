"""Évalue les filtres (contrôles du code + relecteur) contre les verdicts humains d'un audit.

Usage : python scripts/eval_critic.py fiche-v2
Lit data/audit/J2_audit_<version>.md (échantillon) et data/audit/J2_verdicts_<version>.json (verdicts humains).
"""

import json
import re
import sys

from sciforecast.analysis.fiche import Claim, FicheContent, rewording_issue, run_critic
from sciforecast.config import REPO_ROOT, get_settings
from sciforecast.llm.client import LLMClient

version = sys.argv[1] if len(sys.argv) > 1 else "fiche-v2"
audit = REPO_ROOT / "data" / "audit"
text = (audit / f"J2_audit_{version}.md").read_text(encoding="utf-8")
human = {int(k): v for k, v in json.loads((audit / f"J2_verdicts_{version}.json").read_text(encoding="utf-8")).items()}

parts = re.split(r"\n## (\d+)\. ", text)
claims = {}
for i in range(1, len(parts), 2):
    n, block = int(parts[i]), parts[i + 1]
    head = block.split("\n")[0]
    field = re.search(r"— (\w+) \[", head).group(1)
    kind = re.search(r"\[(\w+)\]", head).group(1)
    stmt = re.search(r"\*\*Affirmation :\*\* (.*)", block).group(1)
    quotes = re.findall(r"« (.*?) »", re.search(r"\*\*Citation\(s\) :\*\* (.*)", block).group(1))
    claims[n] = (field, Claim(statement=stmt, kind=kind, chunk_ids=["x"], quotes=quotes))

code_reject = {n: rewording_issue(c) for n, (f, c) in claims.items()}
remaining = [n for n in sorted(claims) if not code_reject[n]]

s = get_settings()
critic = LLMClient(s.llm_base_url, s.llm_critic_model, s.llm_api_key.get_secret_value(), s.llm_timeout_s,
                   s.llm_max_retries)
content = FicheContent(results=[claims[n][1] for n in remaining])  # champ neutre : seul le verdict compte
_, rejected, _ = run_critic(content, critic)
critic.close()
rejected_statements = {r.claim["statement"]: r.reason for r in rejected}

rows = []
for n in sorted(claims):
    stmt = claims[n][1].statement
    if code_reject[n]:
        verdict, why = "rejet code", code_reject[n]
    elif stmt in rejected_statements:
        verdict, why = "rejet relecture", rejected_statements[stmt]
    else:
        verdict, why = "conservée", ""
    rows.append((n, human[n], verdict, why))

caught = [r for r in rows if r[1] == "NON" and r[2] != "conservée"]
missed = [r for r in rows if r[1] == "NON" and r[2] == "conservée"]
false_rej = [r for r in rows if r[1] == "OUI" and r[2] != "conservée"]
kept = [r for r in rows if r[2] == "conservée"]
kept_ok = [r for r in kept if r[1] == "OUI"]
print(f"NON attrapés : {len(caught)}/{len(caught) + len(missed)} | OUI rejetés à tort : {len(false_rej)}/30")
print(f"Précision estimée sur les affirmations conservées : {len(kept_ok)}/{len(kept)} "
      f"({len(kept_ok) / len(kept):.0%})")
for n, h, v, why in rows:
    if (h == "NON") or (v != "conservée"):
        print(f"  {n:>2} humain={h:<3} filtre={v:<15} {why[:110]}")
