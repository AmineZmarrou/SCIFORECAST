"""Évalue les filtres (contrôles du code + relecteur) contre les verdicts humains d'un audit passé.

Usage : python scripts/audit/eval_critic.py fiche-v3 "6,11,17,31,34,37,38"
Le second argument liste les affirmations jugées PARTIEL ou NON par l'humain ; les autres sont OUI.
Le contexte d'attribution vient du fragment cité et du fragment précédent (chunks.jsonl).

Attention : un audit qui a servi à corriger le système ne mesure plus sa qualité ; ce script sert à
vérifier qu'une correction attrape bien les défauts relevés, pas à valider T02.
"""

import re
import sys

from sciforecast.analysis.fiche import (
    PRECEDING_CHARS, Claim, FicheContent, previous_chunk, quote_context, rewording_issue, run_critic,
)
from sciforecast.config import PILOT_SESSION_ID, REPO_ROOT, get_settings
from sciforecast.documents.ingest import load_chunks
from sciforecast.llm.client import LLMClient

version, bad = sys.argv[1], {int(x) for x in sys.argv[2].split(",")}
text = (REPO_ROOT / "data" / "audit" / f"J2_audit_{version}.md").read_text(encoding="utf-8")
chunks = {c.chunk_id: c for cs in load_chunks(REPO_ROOT / "data" / "documents" / PILOT_SESSION_ID).values() for c in cs}

parts = re.split(r"\n## (\d+)\. ", text)
claims: dict[int, Claim] = {}
for i in range(1, len(parts), 2):
    n, block = int(parts[i]), parts[i + 1]
    stmt = re.search(r"\*\*Affirmation :\*\* (.*)", block).group(1)
    quotes = re.findall(r"« (.*?) »", re.search(r"\*\*Citation\(s\) :\*\* (.*)", block).group(1))
    ids = re.search(r"<summary>Fragment\(s\) (.*?)</summary>", block).group(1).split(", ")
    frag = re.search(r"</summary>\n\n(.*?)\n\n</details>", block, re.S).group(1)
    c = Claim(statement=stmt, kind="result", chunk_ids=ids, quotes=quotes)
    first = chunks.get(ids[0])
    prev = previous_chunk(ids[0], chunks)
    lead = [prev.text[-PRECEDING_CHARS:] + " " + first.text] if (prev and first) else []
    c.context = quote_context(quotes[0], lead + [frag])
    claims[n] = c

code = {n: rewording_issue(c) for n, c in claims.items()}
keep = [n for n in sorted(claims) if not code[n]]
s = get_settings()
with LLMClient(s.llm_base_url, s.llm_critic_model, s.llm_api_key.get_secret_value(), s.llm_timeout_s,
               s.llm_max_retries) as critic:
    _, rejected, _ = run_critic(FicheContent(results=[claims[n] for n in keep]), critic)
by_stmt = {r.claim["statement"]: r.reason for r in rejected}

caught = false = 0
for n in sorted(claims):
    reason = code[n] or by_stmt.get(claims[n].statement)
    caught += bool(reason) and n in bad
    false += bool(reason) and n not in bad
    if reason or n in bad:
        human = "KO" if n in bad else "OUI"
        print(f"{n:>2} humain={human:<3} filtre={'REJET' if reason else 'garde':<5} {(reason or '')[:120]}")
kept = [n for n in claims if not (code[n] or by_stmt.get(claims[n].statement))]
ok = [n for n in kept if n not in bad]
print(f"KO attrapés : {caught}/{len(bad)} | OUI rejetés à tort : {false}/{len(claims) - len(bad)} | "
      f"conservées fidèles : {len(ok)}/{len(kept)} ({len(ok) / max(1, len(kept)):.0%})")
