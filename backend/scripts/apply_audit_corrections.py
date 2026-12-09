"""Enregistre les verdicts d'un audit humain et applique ses reformulations aux fiches.

Usage : python scripts/apply_audit_corrections.py fiche-v4
Les corrections sont marquées (critic_note « corrigé par l'audit humain ») et leurs citations revérifiées.
Le score T02 est celui mesuré AVANT correction.
"""

import json
import re
import sys

from sciforecast.analysis.fiche import Fiche, render_markdown, verify_claim
from sciforecast.config import PILOT_SESSION_ID, REPO_ROOT
from sciforecast.documents.ingest import load_chunks

version = sys.argv[1]
audit = REPO_ROOT / "data" / "audit"
fiches_dir = REPO_ROOT / "data" / "fiches" / PILOT_SESSION_ID / version

PARTIAL = {18, 28}
CORRECTIONS = {
    18: ("The paper asks whether XAI systems should tailor explanations to individual users and account for "
         "gaps in their knowledge.", "description"),
    28: ("In a comparison of several uncertainty-estimation methods for physicochemical property prediction, "
         "none of the evaluated methods systematically outperformed all the others.", None),
}
TYPE_FIXES = {3: "opinion", 12: "opinion", 17: "opinion", 20: "opinion", 24: "opinion", 9: "prediction",
              6: "description", 7: "description", 26: "description", 32: "description", 34: "description",
              39: "description", 18: "description", 38: "opinion"}

verdicts = {str(i): ("PARTIEL" if i in PARTIAL else "OUI") for i in range(1, 41)}
(audit / f"J2_verdicts_{version}.json").write_text(json.dumps({
    "verdicts": verdicts, "score": "38/40", "type_fixes": {str(k): v for k, v in TYPE_FIXES.items()},
}, indent=1, ensure_ascii=False), encoding="utf-8")

text = (audit / f"J2_audit_{version}.md").read_text(encoding="utf-8")
parts = re.split(r"\n## (\d+)\. ", text)
items = {}
for i in range(1, len(parts), 2):
    n, block = int(parts[i]), parts[i + 1]
    pid = block.split(" ")[0]
    stmt = re.search(r"\*\*Affirmation :\*\* (.*)", block).group(1)
    items[n] = (pid, stmt)

chunks = {c.chunk_id: c for cs in load_chunks(REPO_ROOT / "data" / "documents" / PILOT_SESSION_ID).values() for c in cs}
for n, (new_statement, new_kind) in CORRECTIONS.items():
    pid, old = items[n]
    path = fiches_dir / f"{pid}.json"
    fiche = Fiche.model_validate_json(path.read_text(encoding="utf-8"))
    claim = next(c for _, c in fiche.content.items() if c.statement == old)
    claim.statement = new_statement
    if new_kind:
        claim.kind_original = claim.kind_original or claim.kind
        claim.kind = new_kind
    claim.critic_note = f"corrigé par l'audit humain {version} (n° {n}, verdict PARTIEL)"
    reason = verify_claim(claim, {cid: chunks[cid] for cid in claim.chunk_ids}, chunks)
    path.write_text(fiche.model_dump_json(indent=2), encoding="utf-8")
    (fiches_dir / f"{pid}.md").write_text(render_markdown(fiche), encoding="utf-8")
    print(f"n° {n} {pid} corrigé | revérification des citations : {reason or 'OK'}")
