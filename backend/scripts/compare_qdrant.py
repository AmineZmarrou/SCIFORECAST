"""Vérifie que l'index local et le serveur Qdrant donnent les mêmes résultats de recherche.
Usage : python scripts/compare_qdrant.py http://127.0.0.1:6333
"""
import sys

from sciforecast.config import get_settings
from sciforecast.index.qdrant_index import open_index

QUERIES = ["accuracy interpretability trade-off", "evaluation of explanations", "SHAP LIME stability",
           "federated learning privacy attacks", "counterfactual explanations"]
s = get_settings()
local = open_index(s.sciforecast_data_dir, s.embedding_model, s.sparse_model)
server = open_index(s.sciforecast_data_dir, s.embedding_model, s.sparse_model, sys.argv[1])
same = 0
for q in QUERIES:
    ha, hb = local.search(q, limit=8), server.search(q, limit=8)
    a, b = [h.chunk.chunk_id for h in ha], [h.chunk.chunk_id for h in hb]
    sa = {h.chunk.chunk_id: round(h.score, 6) for h in ha}
    sb = {h.chunk.chunk_id: round(h.score, 6) for h in hb}
    # RRF donne des scores égaux à des rangs ex aequo : l'ordre entre ex aequo n'est pas défini, y compris à la
    # dernière place (un ex aequo peut entrer ou sortir de la liste). Critère : mêmes scores rang par rang
    # (à 1e-5 près) et mêmes fragments en dehors des ex aequo de la dernière place.
    scores_a, scores_b = [h.score for h in ha], [h.score for h in hb]
    last = min(scores_a + scores_b)
    core_a = {h.chunk.chunk_id for h in ha if h.score > last + 1e-5}
    core_b = {h.chunk.chunk_id for h in hb if h.score > last + 1e-5}
    ok = len(scores_a) == len(scores_b) and all(abs(x - y) < 1e-5 for x, y in zip(scores_a, scores_b)) \
        and core_a == core_b
    same += ok
    print(f"{'identique' if a == b else 'mêmes fragments et scores, ex aequo permutés' if ok else 'DIFFÉRENT'} : {q}"
          + ("" if ok else f"\n  local {sa}\n  serveur {sb}"))
local.client.close()
server.client.close()
print(f"{same}/{len(QUERIES)} recherches identiques")
raise SystemExit(0 if same == len(QUERIES) else 1)
