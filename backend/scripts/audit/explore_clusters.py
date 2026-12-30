"""Explore le regroupement par thème pour plusieurs seuils (aucun appel LLM).

Usage : python scripts/audit/explore_clusters.py 0.25 0.30 0.35   (un seul seuil : affiche les thèmes)
"""

import sys

from sciforecast.config import PILOT_SESSION_ID, REFERENCE_FICHES_VERSION, get_settings
from sciforecast.index.qdrant_index import FastEmbedDense
from sciforecast.synthesis.claims import load_claims
from sciforecast.synthesis.cluster import cluster_claims, content_text, find_duplicates

s = get_settings()
claims = load_claims(s.sciforecast_data_dir / "fiches" / PILOT_SESSION_ID / REFERENCE_FICHES_VERSION)
embedder = FastEmbedDense(s.embedding_model, s.sciforecast_data_dir / "models")
vectors = embedder.embed_documents([content_text(c.statement) for c in claims])
dup = find_duplicates(claims, vectors)
keep = [i for i, c in enumerate(claims) if c.claim_id not in dup]
claims, vectors = [claims[i] for i in keep], [vectors[i] for i in keep]
print(f"doublons retirés : {len(dup)} -> {dup}")
for t in [float(x) for x in sys.argv[1:]] or [0.30]:
    themes, isolated, desc = cluster_claims(claims, vectors, t)
    covered = {c.paper_id for th in themes for c in th}
    sizes = sorted((len(th) for th in themes), reverse=True)
    print(f"=== seuil {t} : {len(themes)} thèmes {sizes[:8]}, {len(isolated)} isolées, {len(desc)} descriptions, "
          f"{len(covered)} articles dans les thèmes")
    if len(sys.argv) <= 2:
        for i, th in enumerate(themes, start=1):
            print(f"-- T{i} : {len(th)} affirmations, {len({c.paper_id for c in th})} articles")
            for c in th:
                print(f"     {c.claim_id} [{c.kind[:4]}] {content_text(c.statement)[:105]}")
        print("-- isolées :", [c.claim_id for c in isolated])
