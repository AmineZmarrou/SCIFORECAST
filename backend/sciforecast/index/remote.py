"""Index et embeddings distants (rag-service), avec la même interface que ChunkIndex et FastEmbedDense pour ce
qu'utilisent les fiches (search) et la synthèse (embed_documents). Appels à travers le disjoncteur."""

from collections.abc import Sequence

from ..documents.models import Chunk
from ..services.common import CircuitBreaker, ServiceUnavailable, call_from_thread
from .qdrant_index import Hit

_BREAKER = CircuitBreaker("rag")  # partagé par tous les appels du processus


class RagError(RuntimeError):
    pass


def _post(base_url: str, token: str | None, path: str, json: dict, transport=None) -> dict:
    try:
        r = call_from_thread("rag", base_url, token, _BREAKER, "POST", path, transport=transport, json=json)
    except ServiceUnavailable as exc:
        raise RagError(str(exc)) from exc
    if r.status_code != 200:
        raise RagError(f"service « rag » : HTTP {r.status_code} {r.text[:200]}")
    return r.json()


class RemoteIndex:
    def __init__(self, base_url: str, token: str | None, transport=None) -> None:
        self.base_url, self.token, self.transport = base_url, token, transport
        self.dense = RemoteDense(base_url, token, transport)

    def search(self, query: str, limit: int = 8, paper_ids: list[str] | None = None) -> list[Hit]:
        body = _post(self.base_url, self.token, "/search",
                     {"query": query, "limit": limit, "paper_ids": paper_ids}, self.transport)
        return [Hit(Chunk(**h["chunk"]), float(h["score"])) for h in body["hits"]]


class RemoteDense:
    BATCH = 256

    def __init__(self, base_url: str, token: str | None, transport=None) -> None:
        self.base_url, self.token, self.transport = base_url, token, transport

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        out: list[list[float]] = []
        texts = list(texts)
        for i in range(0, len(texts), self.BATCH):
            out += _post(self.base_url, self.token, "/embed", {"texts": texts[i:i + self.BATCH]},
                         self.transport)["vectors"]
        return out
