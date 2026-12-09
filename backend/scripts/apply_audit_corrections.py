"""Applique aux fiches les corrections décidées par un audit humain.

Usage : python scripts/apply_audit_corrections.py <fichier de corrections JSON>

Format du fichier (data/audit/J2_corrections_<nom>.json) :
{
  "audit": "J2_audit_fiche-v5_repaired.md",   # grille d'audit (numéros -> affirmations)
  "version": "fiche-v5",                       # dossier de fiches à corriger
  "label": "audit de contrôle fiche-v5",
  "score": "20/20",
  "verdicts": {"1": "OUI", ...},
  "types": {"1": "opinion", ...},                         # correction du type seul
  "statements": {"2": "New statement", ...},              # reformulation (citations inchangées)
  "splits": {"7": [{"field": "limitations", "kind": "result", "statement": "...", "quote_index": 0}, ...]}
}
Chaque affirmation modifiée est marquée dans critic_note et ses citations sont revérifiées.
Le script est idempotent : une correction déjà appliquée est ignorée.
"""

import json
import re
import sys
from pathlib import Path

from sciforecast.analysis.fiche import LIST_FIELDS, Claim, Fiche, render_markdown, verify_claim
from sciforecast.config import PILOT_SESSION_ID, REPO_ROOT
from sciforecast.documents.ingest import load_chunks

spec = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
audit_dir = REPO_ROOT / "data" / "audit"
fiches_dir = REPO_ROOT / "data" / "fiches" / PILOT_SESSION_ID / spec["version"]
mark = spec["label"]

text = (audit_dir / spec["audit"]).read_text(encoding="utf-8")
parts = re.split(r"\n## (\d+)\. ", text)
items = {}
for i in range(1, len(parts), 2):
    n, block = int(parts[i]), parts[i + 1]
    items[n] = (block.split(" ")[0], re.search(r"\*\*Affirmation :\*\* (.*)", block).group(1))

chunks = {c.chunk_id: c for cs in load_chunks(REPO_ROOT / "data" / "documents" / PILOT_SESSION_ID).values() for c in cs}
numbers = sorted({int(k) for key in ("types", "statements", "splits") for k in spec.get(key, {})})

for n in numbers:
    pid, original = items[n]
    path = fiches_dir / f"{pid}.json"
    fiche = Fiche.model_validate_json(path.read_text(encoding="utf-8"))
    found = [(f, c) for f, c in fiche.content.items() if c.statement == original]
    if not found:
        print(f"n° {n} {pid} : déjà corrigé ou introuvable, ignoré")
        continue
    field, claim = found[0]
    note = f"{mark} (n° {n})"
    if note in (claim.critic_note or ""):
        print(f"n° {n} {pid} : déjà corrigé, ignoré")
        continue
    if str(n) in spec.get("splits", {}):
        getattr(fiche.content, field).remove(claim) if field in LIST_FIELDS else setattr(fiche.content, field, None)
        for part in spec["splits"][str(n)]:
            new = claim.model_copy(update={
                "statement": part["statement"], "kind": part["kind"], "kind_original": claim.kind,
                "quotes": [claim.quotes[part["quote_index"]]], "critic_note": f"scindé par {note}"})
            reason = verify_claim(new, {cid: chunks[cid] for cid in new.chunk_ids}, chunks)
            getattr(fiche.content, part["field"]).append(new)
            print(f"n° {n} {pid} : scindé -> {part['field']} [{part['kind']}] | citations : {reason or 'OK'}")
    else:
        if str(n) in spec.get("statements", {}):
            claim.statement = spec["statements"][str(n)]
        if str(n) in spec.get("types", {}) and claim.kind != spec["types"][str(n)]:
            claim.kind_original = claim.kind_original or claim.kind
            claim.kind = spec["types"][str(n)]
        claim.critic_note = f"{(claim.critic_note or '').strip()} | corrigé par {note}".strip(" |")
        reason = verify_claim(claim, {cid: chunks[cid] for cid in claim.chunk_ids}, chunks)
        print(f"n° {n} {pid} : corrigé [{claim.kind}] | citations : {reason or 'OK'}")
    path.write_text(fiche.model_dump_json(indent=2), encoding="utf-8")
    (fiches_dir / f"{pid}.md").write_text(render_markdown(fiche), encoding="utf-8")
