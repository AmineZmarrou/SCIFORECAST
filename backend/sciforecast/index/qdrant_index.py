"""Index vectoriel hybride (F07) : embeddings denses + BM25, fusion par rangs (RRF).

Qdrant tourne en mode local (fichiers sur disque, sans serveur). Pour passer à un serveur Qdrant,
il suffit de construire `QdrantClient(url=...)` au lieu de `QdrantClient(path=...)`.
Les modèles (fastembed, ONNX, sur CPU) sont gratuits et open source :
- BAAI/bge-small-en-v1.5 (MIT), 384 dimensions ;
- Qdrant/bm25 pour les mots-clés.
"""

import uuid
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from qdrant_client import QdrantClient, models

from ..documents.models import Chunk

COLLECTION = "chunks"
DENSE = "dense"
SPARSE = "bm25"
_NS = uuid.UUID("6f1c1f5e-6a0b-4a8e-9a7e-5c1f2b3d4e5f")


class DenseEmbedder(Protocol):
    dim: int

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]: ...
    def embed_query(self, text: str) -> list[float]: ...


class SparseEmbedder(Protocol):
    def embed_documents(self, texts: Sequence[str]) -> list[models.SparseVector]: ...
    def embed_query(self, text: str) -> models.SparseVector: ...


class FastEmbedDense:
    def __init__(self, model_name: str, cache_dir: Path) -> None:
        from fastembed import TextEmbedding

        self._m = TextEmbedding(model_name=model_name, cache_dir=str(cache_dir))
        self.dim = len(next(iter(self._m.embed(["dimension"]))))

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        return [v.tolist() for v in self._m.embed(list(texts), batch_size=16)]

    def embed_query(self, text: str) -> list[float]:
        return next(iter(self._m.query_embed(text))).tolist()


class FastEmbedSparse:
    def __init__(self, model_name: str, cache_dir: Path) -> None:
        from fastembed import SparseTextEmbedding

        self._m = SparseTextEmbedding(model_name=model_name, cache_dir=str(cache_dir))

    @staticmethod
    def _conv(e) -> models.SparseVector:
        return models.SparseVector(indices=e.indices.tolist(), values=e.values.tolist())

    def embed_documents(self, texts: Sequence[str]) -> list[models.SparseVector]:
        return [self._conv(e) for e in self._m.embed(list(texts))]

    def embed_query(self, text: str) -> models.SparseVector:
        return self._conv(next(iter(self._m.query_embed(text))))


@dataclass
class Hit:
    chunk: Chunk
    score: float


def point_id(chunk_id: str) -> str:
    return str(uuid.uuid5(_NS, chunk_id))


class ChunkIndex:
    def __init__(self, client: QdrantClient, dense: DenseEmbedder, sparse: SparseEmbedder) -> None:
        self.client = client
        self.dense = dense
        self.sparse = sparse
        if not client.collection_exists(COLLECTION):
            client.create_collection(
                COLLECTION,
                vectors_config={DENSE: models.VectorParams(size=dense.dim, distance=models.Distance.COSINE)},
                sparse_vectors_config={SPARSE: models.SparseVectorParams(modifier=models.Modifier.IDF)},
            )

    def upsert(self, chunks: Iterable[Chunk], batch: int = 32) -> int:
        chunks = list(chunks)
        for i in range(0, len(chunks), batch):
            part = chunks[i:i + batch]
            texts = [c.text for c in part]
            dense_vecs = self.dense.embed_documents(texts)
            sparse_vecs = self.sparse.embed_documents(texts)
            self.client.upsert(COLLECTION, points=[
                models.PointStruct(id=point_id(c.chunk_id), vector={DENSE: d, SPARSE: s}, payload=c.model_dump())
                for c, d, s in zip(part, dense_vecs, sparse_vecs)
            ])
        return len(chunks)

    def delete_paper(self, paper_id: str) -> None:
        self.client.delete(COLLECTION, points_selector=models.FilterSelector(filter=_paper_filter([paper_id])))

    def search(self, query: str, limit: int = 8, paper_ids: list[str] | None = None,
               prefetch_limit: int = 30) -> list[Hit]:
        conditions = [models.FieldCondition(key="content_level", match=models.MatchValue(value="abstract"))]
        if paper_ids:
            conditions.append(models.FieldCondition(key="paper_id", match=models.MatchAny(any=paper_ids)))
        flt = models.Filter(must=conditions)
        res = self.client.query_points(
            COLLECTION,
            prefetch=[
                models.Prefetch(query=self.dense.embed_query(query), using=DENSE, limit=prefetch_limit, filter=flt),
                models.Prefetch(query=self.sparse.embed_query(query), using=SPARSE, limit=prefetch_limit, filter=flt),
            ],
            query=models.FusionQuery(fusion=models.Fusion.RRF),
            limit=limit,
            with_payload=True,
        )
        return [Hit(Chunk(**p.payload), p.score) for p in res.points]

    def count(self, paper_id: str | None = None) -> int:
        flt = _paper_filter([paper_id]) if paper_id else None
        return self.client.count(COLLECTION, count_filter=flt, exact=True).count

    def has_chunks(self, chunks: list[Chunk]) -> bool:
        """Vrai si l'index contient déjà ces fragments avec le même texte (vecteurs encore valides).
        Les métadonnées qui ont changé (section, pages…) sont alors mises à jour sans ré-encodage."""
        if not chunks or self.count(chunks[0].paper_id) != len(chunks):
            return False
        found = {p.id: p.payload or {} for p in
                 self.client.retrieve(COLLECTION, ids=[point_id(c.chunk_id) for c in chunks], with_payload=True)}
        if any(found.get(point_id(c.chunk_id), {}).get("text") != c.text for c in chunks):
            return False
        for c in chunks:
            pid = point_id(c.chunk_id)
            if found[pid] != c.model_dump():
                self.client.overwrite_payload(COLLECTION, payload=c.model_dump(), points=[pid])
        return True


def _paper_filter(paper_ids: list[str]) -> models.Filter:
    return models.Filter(must=[models.FieldCondition(key="paper_id", match=models.MatchAny(any=paper_ids))])


def make_client(data_dir: Path, url: str | None = None) -> QdrantClient:
    """Serveur Qdrant si `url` est donnée (plusieurs processus possibles), sinon mode local sur disque."""
    return QdrantClient(url=url, timeout=60) if url else QdrantClient(path=str(data_dir / "qdrant"))


def open_index(data_dir: Path, embedding_model: str, sparse_model: str, url: str | None = None) -> ChunkIndex:
    cache = data_dir / "models"
    client = make_client(data_dir, url)
    return ChunkIndex(client, FastEmbedDense(embedding_model, cache), FastEmbedSparse(sparse_model, cache))
