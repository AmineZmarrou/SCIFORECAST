"""Prépare la grille d'audit humain du critère T02.

La vérification automatique prouve que la citation existe dans la source. Elle ne prouve pas que
la phrase reformulée par le LLM dit la même chose que la citation. T02 demande donc un audit humain
d'un échantillon : >= 90 % des affirmations échantillonnées doivent être jugées soutenues.

Usage : python scripts/audit/audit_sample.py [taille=40] [graine=7] [version=fiche-v2]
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
version = sys.argv[3] if len(sys.argv) > 3 else "fiche-v2"
only_repaired = len(sys.argv) > 4 and sys.argv[4] == "repaired"  # audit de contrôle de la passe de complétude
data = REPO_ROOT / "data"
chunks = {c.chunk_id: c for cs in load_chunks(data / "documents" / PILOT_SESSION_ID).values() for c in cs}

items = []
for path in sorted(glob.glob(str(data / "fiches" / PILOT_SESSION_ID / version / "*.json"))):
    f = Fiche.model_validate_json(Path(path).read_text(encoding="utf-8"))
    items += [(f, field, claim) for field, claim in f.content.items() if claim.repaired_from or not only_repaired]

sample = random.Random(seed).sample(items, min(size, len(items)))
lines = [
    "# Audit humain des fiches (critère T02)",
    "",
    f"Version {version}. Échantillon aléatoire de {len(sample)} affirmations sur {len(items)} conservées (graine {seed}).",
    "Pour chaque ligne, lire la citation et le fragment, puis indiquer si l'**affirmation** est soutenue :",
    "**OUI** (fidèle), **PARTIEL** (exagérée ou incomplète), **NON** (contredite ou absente).",
    "Vérifier aussi le type : description (ce que fait l'article : objectif, méthode, périmètre, contribution),",
    "result (constat ou mesure rapportés, y compris ceux d'une revue de littérature), opinion (jugement,",
    "appréciation, recommandation), prediction (conséquence future anticipée).",
    "",
    "Seuil T02 : au moins 90 % de OUI.",
    "",
]
for i, (f, field, claim) in enumerate(sample, start=1):
    frag = " ".join(chunks[cid].text for cid in claim.chunk_ids if cid in chunks)
    lines += [
        f"## {i}. {f.paper_id} — {field} [{claim.kind}] (correspondance : {claim.match} ; relecture : {claim.support})",
        f"*{f.title}* ({f.year})",
        "",
        f"**Affirmation :** {claim.statement}",
        "",
        "**Citation(s) :** " + " ; ".join(f"« {q} »" for q in claim.quotes),
        "",
        f"<details><summary>Fragment(s) {', '.join(claim.chunk_ids)}</summary>\n\n{frag}\n\n</details>",
        "",
        "**Verdict :** ____  **Type correct :** ____  **Remarque :**",
        "",
    ]
out = data / "audit" / f"J2_audit_{version}{'_repaired' if only_repaired else ''}.md"
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text("\n".join(lines), encoding="utf-8")
print(f"{len(sample)} affirmations -> {out}")
