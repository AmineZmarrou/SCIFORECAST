"""Prépare la grille d'audit humain du critère T02.

La vérification automatique prouve que la citation existe dans la source. Elle ne prouve pas que
la phrase reformulée par le LLM dit la même chose que la citation. T02 demande donc un audit humain
d'un échantillon : >= 90 % des affirmations échantillonnées doivent être jugées soutenues.

Usage : python scripts/audit_sample.py [taille=40] [graine=7]
Sortie : data/audit/J2_audit.md (hors Git : contient des extraits d'articles, NF02) (à remplir : colonne « Verdict » = OUI / PARTIEL / NON).
"""

import glob
import random
import sys
from pathlib import Path

from sciforecast.analysis.fiche import Fiche
from sciforecast.config import PILOT_SESSION_ID, REPO_ROOT
from sciforecast.documents.ingest import load_chunks

size = int(sys.argv[1]) if len(sys.argv) > 1 else 40
seed = int(sys.argv[2]) if len(sys.argv) > 2 else 7
data = REPO_ROOT / "data"
chunks = {c.chunk_id: c for cs in load_chunks(data / "documents" / PILOT_SESSION_ID).values() for c in cs}

items = []
for path in sorted(glob.glob(str(data / "fiches" / PILOT_SESSION_ID / "*.json"))):
    f = Fiche.model_validate_json(Path(path).read_text(encoding="utf-8"))
    c = f.content
    for field, claim in [("objective", c.objective), ("method", c.method), ("data_context", c.data_context),
                         *[("results", x) for x in c.results], *[("limitations", x) for x in c.limitations],
                         *[("perspectives", x) for x in c.perspectives]]:
        if claim:
            items.append((f, field, claim))

sample = random.Random(seed).sample(items, min(size, len(items)))
lines = [
    "# Audit humain des fiches (critère T02)",
    "",
    f"Échantillon aléatoire de {len(sample)} affirmations sur {len(items)} conservées (graine {seed}).",
    "Pour chaque ligne, lire la citation et le fragment, puis indiquer si l'**affirmation** est soutenue :",
    "**OUI** (fidèle), **PARTIEL** (exagérée ou incomplète), **NON** (contredite ou absente).",
    "Vérifier aussi que le type (result / opinion / prediction) est correct.",
    "",
    "Seuil T02 : au moins 90 % de OUI.",
    "",
]
for i, (f, field, claim) in enumerate(sample, start=1):
    frag = " ".join(chunks[cid].text for cid in claim.chunk_ids if cid in chunks)
    lines += [
        f"## {i}. {f.paper_id} — {field} [{claim.kind}] (correspondance : {claim.match})",
        f"*{f.title}* ({f.year})",
        "",
        f"**Affirmation :** {claim.statement}",
        "",
        f"**Citation :** « {claim.quote} »",
        "",
        f"<details><summary>Fragment(s) {', '.join(claim.chunk_ids)}</summary>\n\n{frag}\n\n</details>",
        "",
        "**Verdict :** ____  **Type correct :** ____  **Remarque :**",
        "",
    ]
out = data / "audit" / "J2_audit.md"
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text("\n".join(lines), encoding="utf-8")
print(f"{len(sample)} affirmations -> {out}")
