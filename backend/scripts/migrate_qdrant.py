"""Copie l'index local (data/qdrant) vers un serveur Qdrant, sans recalculer les vecteurs.
Usage : python scripts/migrate_qdrant.py http://127.0.0.1:6333
Les points gardent leurs identifiants : relancer la copie ne crée pas de doublon. L'index local n'est pas modifié.
"""
import sys

from qdrant_client import QdrantClient, models

from sciforecast.config import get_settings
from sciforecast.index.qdrant_index import COLLECTION

url = sys.argv[1]
src = QdrantClient(path=str(get_settings().sciforecast_data_dir / "qdrant"))
dst = QdrantClient(url=url, timeout=60)
info = src.get_collection(COLLECTION)
if not dst.collection_exists(COLLECTION):
    dst.create_collection(COLLECTION, vectors_config=info.config.params.vectors,
                          sparse_vectors_config=info.config.params.sparse_vectors)
offset, copied = None, 0
while True:
    points, offset = src.scroll(COLLECTION, limit=256, offset=offset, with_payload=True, with_vectors=True)
    if points:
        dst.upsert(COLLECTION, points=[models.PointStruct(id=p.id, vector=p.vector, payload=p.payload) for p in points])
        copied += len(points)
    if offset is None:
        break
n_src, n_dst = src.count(COLLECTION, exact=True).count, dst.count(COLLECTION, exact=True).count
print(f"copiés : {copied} | local : {n_src} | serveur : {n_dst}")
src.close()
dst.close()
raise SystemExit(0 if n_src == n_dst else 1)
