"""Dédoublonnage (F02) : DOI normalisé, identifiant source, puis titre + premier auteur + année.

Une prépublication et sa version publiée sont rapprochées : la version publiée est conservée
et la prépublication est référencée dans `related_versions` (elle n'est pas confondue avec elle).
"""

import re
import unicodedata

from .models import DuplicateRecord, Paper

_DOI_PREFIXES = ("https://doi.org/", "http://doi.org/", "https://dx.doi.org/", "http://dx.doi.org/", "doi:")
_MIN_TITLE_KEY_LEN = 15  # évite de fusionner des titres génériques ("Introduction", "Editorial")


def normalize_doi(doi: str | None) -> str | None:
    if not doi:
        return None
    d = doi.strip().lower()
    for prefix in _DOI_PREFIXES:
        if d.startswith(prefix):
            d = d[len(prefix):]
            break
    d = d.strip().rstrip(".")
    return d if d.startswith("10.") and "/" in d else None


def normalize_text(text: str) -> str:
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = re.sub(r"[^a-z0-9]+", " ", text.casefold())
    return " ".join(text.split())


def _first_author_key(paper: Paper) -> str:
    if not paper.authors:
        return ""
    parts = normalize_text(paper.authors[0]).split()
    return parts[-1] if parts else ""


def _title_key(paper: Paper) -> str | None:
    t = normalize_text(paper.title)
    return t if len(t) >= _MIN_TITLE_KEY_LEN else None


def deduplicate(papers: list[Paper]) -> tuple[list[Paper], list[DuplicateRecord]]:
    """Retourne (articles uniques dans l'ordre de rang, doublons supprimés). Ne modifie pas l'entrée."""
    papers = [p.model_copy(deep=True) for p in papers]
    kept: list[Paper] = []
    duplicates: list[DuplicateRecord] = []
    by_doi: dict[str, Paper] = {}
    by_id: dict[str, Paper] = {}
    by_title_author: dict[tuple[str, str], list[Paper]] = {}

    def index(p: Paper) -> None:
        by_id[p.openalex_id] = p
        if p.doi:
            by_doi[p.doi] = p
        tk = _title_key(p)
        if tk:
            by_title_author.setdefault((tk, _first_author_key(p)), []).append(p)

    def unindex(p: Paper) -> None:
        by_id.pop(p.openalex_id, None)
        if p.doi and by_doi.get(p.doi) is p:
            del by_doi[p.doi]
        tk = _title_key(p)
        if tk:
            lst = by_title_author.get((tk, _first_author_key(p)), [])
            if p in lst:
                lst.remove(p)

    for p in papers:
        if p.openalex_id in by_id:
            duplicates.append(
                DuplicateRecord(removed_id=p.openalex_id, kept_id=by_id[p.openalex_id].openalex_id, reason="openalex_id")
            )
            continue
        if p.doi and p.doi in by_doi:
            k = by_doi[p.doi]
            duplicates.append(DuplicateRecord(removed_id=p.openalex_id, kept_id=k.openalex_id, reason="doi"))
            continue

        tk = _title_key(p)
        match: Paper | None = None
        if tk:
            for cand in by_title_author.get((tk, _first_author_key(p)), []):
                if cand.publication_year == p.publication_year and cand.is_preprint == p.is_preprint:
                    match = cand
                    break
                if cand.is_preprint != p.is_preprint and abs(cand.publication_year - p.publication_year) <= 2:
                    match = cand
                    break

        if match is None:
            kept.append(p)
            index(p)
            continue

        if match.is_preprint == p.is_preprint:
            duplicates.append(DuplicateRecord(removed_id=p.openalex_id, kept_id=match.openalex_id, reason="title_author_year"))
            continue

        # Prépublication <-> version publiée : on garde la version publiée, à la place de la mieux classée.
        published, preprint = (p, match) if match.is_preprint else (match, p)
        published.related_versions.append(preprint.openalex_id)
        duplicates.append(DuplicateRecord(removed_id=preprint.openalex_id, kept_id=published.openalex_id, reason="preprint_of_published"))
        if published is p:
            pos = kept.index(match)
            unindex(match)
            kept[pos] = p
            index(p)
        # Un retour ultérieur de la prépublication reste un doublon.
        by_id[preprint.openalex_id] = published
        if preprint.doi:
            by_doi[preprint.doi] = published

    return kept, duplicates
