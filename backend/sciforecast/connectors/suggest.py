"""Suggestions de requête pendant la saisie, d'après les mots-clés d'OpenAlex (autocomplétion, gratuite).

L'autocomplétion d'OpenAlex complète un début de mot mais ne corrige pas les fautes (« deep lerning » ne
renvoie rien). Repli : on raccourcit la saisie jusqu'à obtenir des réponses, puis on ne garde que celles qui
ressemblent à ce qui a été tapé. Une faute au tout début d'une expression n'est pas rattrapée.
"""

from difflib import SequenceMatcher

from .openalex import OpenAlexClient

MAX_SUGGESTIONS = 8
MIN_PREFIX = 4
CUTS = (1, 2, 3, 4, 6, 8, 10)  # caractères retirés à chaque nouvel essai
MIN_SIMILARITY = 0.8


def _keywords(client: OpenAlexClient, q: str) -> list[dict]:
    out = []
    for r in client.autocomplete("keywords", q):
        label = str(r.get("display_name") or "").strip()
        works = int(r.get("works_count") or 0)
        # La requête de collecte interdit la virgule et « | » ; un guillemet casserait l'expression exacte.
        if label and works and not any(c in label for c in ',|"'):
            out.append({"label": label, "works_count": works, "corrected": False})
    return out


def _similarity(typed: str, label: str) -> float:
    a, b = typed.lower(), label.lower()
    return max(SequenceMatcher(None, a, x).ratio() for x in (b, b[:len(a)]))


def suggest(client: OpenAlexClient, term: str) -> list[dict]:
    term = " ".join(term.split())
    found = _keywords(client, term)
    if found:
        return found[:MAX_SUGGESTIONS]
    for cut in CUTS:
        prefix = term[:-cut].rstrip()
        if len(prefix) < MIN_PREFIX:
            break
        close = [(s, c) for c in _keywords(client, prefix) if (s := _similarity(term, c["label"])) >= MIN_SIMILARITY]
        if close:
            close.sort(key=lambda x: (-x[0], -x[1]["works_count"]))
            return [dict(c, corrected=True) for _, c in close[:MAX_SUGGESTIONS]]
    return []
