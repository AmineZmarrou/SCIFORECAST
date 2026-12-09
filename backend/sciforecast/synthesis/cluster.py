"""Regroupement des affirmations par thème (module 5).

Méthode : embeddings des affirmations (même modèle que l'index), puis classification ascendante
hiérarchique à liaison moyenne sur la distance cosinus, arrêtée à un seuil. Écrite avec numpy :
pour quelques centaines d'affirmations, pas besoin de HDBSCAN ni de BERTopic (cahier des charges :
« BERTopic ou HDBSCAN selon le volume »).

Les affirmations de description (objectif, méthode, périmètre) sont regroupées à part : elles disent
ce que fait chaque article, pas ce que la littérature établit, et ne doivent pas diluer les thèmes.
"""

from collections.abc import Sequence

import re

import numpy as np

from .claims import ClaimRecord

DEFAULT_THRESHOLD = 0.30   # distance cosinus moyenne maximale entre deux groupes fusionnés
MIN_THEME_PAPERS = 2       # un thème doit réunir au moins deux articles ; sinon « affirmations isolées »
DUPLICATE_DISTANCE = 0.05  # deux affirmations du même article plus proches que ça : doublon

# Formules d'attribution retirées avant le calcul des embeddings : elles sont communes à toutes les
# affirmations et écrasaient le contenu (premier essai : un thème fourre-tout de 63 affirmations).
_FRAME = re.compile(
    r"^(?:(?:the|this) (?:paper|survey|review|article|study|authors?|perspective)|they|authors?|"
    r"reference \(\d+\)|the surveyed study|the authors of \[\d+\]|[A-Z][\w\-]+(?: et al\.)?(?: and [A-Z][\w\-]+)?"
    r" \(\d{4}\))\s+(?:also\s+)?(?:states?|notes?|reports?|claims?|argues?|contends?|suggests?|mentions?|"
    r"highlights?|points? out|identif(?:y|ies)|calls? for|anticipates?|finds?|found|shows?|observes?)"
    r"(?: that)?\s+", re.IGNORECASE)


def content_text(statement: str) -> str:
    """Affirmation sans sa formule d'attribution, pour le calcul de similarité seulement."""
    text = _FRAME.sub("", statement.strip(), count=1)
    return text[:1].upper() + text[1:] if text else statement


def normalize(vectors: Sequence[Sequence[float]]) -> np.ndarray:
    m = np.asarray(vectors, dtype=np.float64)
    norms = np.linalg.norm(m, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    return m / norms


def average_linkage(vectors: np.ndarray, threshold: float) -> list[list[int]]:
    """Classification ascendante hiérarchique, liaison moyenne, distance cosinus. Déterministe."""
    n = len(vectors)
    if n == 0:
        return []
    dist = 1.0 - vectors @ vectors.T
    np.fill_diagonal(dist, np.inf)
    clusters: dict[int, list[int]] = {i: [i] for i in range(n)}
    d = {(i, j): dist[i, j] for i in range(n) for j in range(i + 1, n)}
    while len(clusters) > 1:
        (a, b), best = min(d.items(), key=lambda kv: (kv[1], kv[0]))
        if best > threshold:
            break
        merged = clusters[a] + clusters[b]
        del clusters[b]
        clusters[a] = merged
        for k in list(d):
            if b in k:
                del d[k]
        for c in clusters:
            if c == a:
                continue
            key = (min(a, c), max(a, c))
            d[key] = float(np.mean(dist[np.ix_(merged, clusters[c])]))
    return sorted((sorted(v) for v in clusters.values()), key=lambda g: (-len(g), g[0]))


def find_duplicates(claims: list[ClaimRecord], vectors: Sequence[Sequence[float]]) -> dict[str, str]:
    """Doublons au sein d'un même article : {claim_id retiré : claim_id gardé} (le premier est gardé)."""
    vecs = normalize(vectors)
    dup: dict[str, str] = {}
    for i, a in enumerate(claims):
        if a.claim_id in dup:
            continue
        for j in range(i + 1, len(claims)):
            b = claims[j]
            if b.paper_id == a.paper_id and b.claim_id not in dup and 1 - float(vecs[i] @ vecs[j]) < DUPLICATE_DISTANCE:
                dup[b.claim_id] = a.claim_id
    return dup


def cluster_claims(claims: list[ClaimRecord], vectors: Sequence[Sequence[float]],
                   threshold: float = DEFAULT_THRESHOLD) -> tuple[list[list[ClaimRecord]], list[ClaimRecord],
                                                                  list[ClaimRecord]]:
    """Retourne (thèmes, affirmations isolées, descriptions d'articles).
    `vectors` doit être calculé sur `content_text(statement)`. Les doublons doivent être retirés avant."""
    content_idx = [i for i, c in enumerate(claims) if c.kind != "description"]
    descriptions = [c for c in claims if c.kind == "description"]
    if not content_idx:
        return [], [], descriptions
    vecs = normalize([vectors[i] for i in content_idx])
    groups = average_linkage(vecs, threshold)
    themes, isolated = [], []
    for g in groups:
        members = [claims[content_idx[i]] for i in g]
        if len({c.paper_id for c in members}) >= MIN_THEME_PAPERS:
            themes.append(members)
        else:
            isolated.extend(members)
    return themes, isolated, descriptions
