"""Diagnostic : pour chaque citation rejetée, cherche le passage le plus proche dans les fragments cités."""

import difflib
import glob
import sys

from sciforecast.analysis.fiche import Fiche, _norm
from sciforecast.documents.ingest import load_chunks

SESSION = "20261207T192859Z-f44a6e"
chunks = {c.chunk_id: c for cs in load_chunks(__import__("pathlib").Path(f"../data/documents/{SESSION}")).values() for c in cs}
limit = int(sys.argv[1]) if len(sys.argv) > 1 else 12
shown = 0
for path in sorted(glob.glob(f"../data/fiches/{SESSION}/*.json")):
    fiche = Fiche.model_validate_json(open(path, encoding="utf-8").read())
    for u in fiche.unsupported:
        quote = u.claim.get("quote", "")
        best, best_ratio = "", 0.0
        for cid in u.claim.get("chunk_ids", []):
            if cid not in chunks:
                continue
            text = chunks[cid].text
            q = _norm(quote)
            t = _norm(text)
            sm = difflib.SequenceMatcher(None, t, q, autojunk=False)
            m = sm.find_longest_match(0, len(t), 0, len(q))
            start = max(0, m.a - m.b)
            window = t[start:start + len(q)]
            ratio = difflib.SequenceMatcher(None, window, q, autojunk=False).ratio()
            if ratio > best_ratio:
                best, best_ratio = window, ratio
        print(f"--- {fiche.paper_id} [{u.field}] ratio={best_ratio:.2f} ids={u.claim.get('chunk_ids')}")
        print(f"  QUOTE : {quote!r}")
        print(f"  TEXTE : {best!r}")
        shown += 1
        if shown >= limit:
            sys.exit(0)
