"""Contrôle de pertinence d'un article (après la recherche d'OpenAlex sur le titre et le résumé).

Le tri par citations fait remonter des articles très cités qui ne mentionnent le sujet qu'en passant. La règle
est volontairement prudente : un article n'est écarté que si ni le sujet ni un mot-clé ne figure dans le titre,
et que le sujet n'est mentionné qu'une seule fois, dans le dernier tiers du résumé. Un sigle introduit
(« graph neural network (GNN) ») compte comme une mention. Si aucune mention n'est retrouvée (variantes propres
à la recherche d'OpenAlex), l'article est gardé. Ce n'est pas un jugement scientifique de pertinence.
"""

import re

from .topics import query_terms

PASSING_FROM = 0.66  # une mention unique au-delà de cette position du résumé est « en passant »
_NOT_GROUP = re.compile(r'\bNOT\s+(\([^)]*\)|"[^"]*"|\S+)')
_WORD = re.compile(r"[a-z0-9]+")
_ACRONYM = re.compile(r"\(\s*([A-Z][A-Za-z\-]{1,9}?)s?\s*\)")


def _normalize(text: str) -> str:
    """Minuscules, sans tirets ni pluriels simples ; « artificial intelligence » et « AI » sont équivalents."""
    words = _WORD.findall((text or "").lower())
    words = [w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith("ss") else w for w in words]
    return " " + " ".join(words).replace("artificial intelligence", "ai") + " "


def required_terms(query: str) -> list[str]:
    """Termes recherchés (ceux précédés de NOT sont ignorés), normalisés."""
    terms = (_normalize(t) for t in query_terms(_NOT_GROUP.sub(" ", query)))
    return [t for t in dict.fromkeys(terms) if t.strip()]


def _mentions(term: str, abstract: str) -> list[float]:
    """Positions relatives (0 à 1) des mentions d'un terme, sigle introduit « terme (SIGLE) » compris."""
    normalized = _normalize(abstract)
    positions = [m.start() / len(normalized) for m in re.finditer(re.escape(term), normalized)]
    for definition in _ACRONYM.finditer(abstract):
        if _normalize(abstract[max(0, definition.start() - 80):definition.start()]).endswith(term):
            uses = re.finditer(rf"\b{re.escape(definition.group(1))}s?\b", abstract)
            positions += [u.start() / len(abstract) for u in uses
                          if not definition.start() <= u.start() < definition.end()]
    return positions


def mentioned_only_in_passing(title: str, abstract: str, terms: list[str], keywords: list[str] | None = None) -> bool:
    title_n = _normalize(title)
    if any(t in title_n for t in [*terms, *(_normalize(k) for k in keywords or [])]):
        return False
    positions = [p for t in terms for p in _mentions(t, abstract)]
    return len(positions) == 1 and positions[0] >= PASSING_FROM
