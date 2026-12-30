"""Connecteur OpenAlex (F01, F03, F04, F05).

- construit le filtre à partir des paramètres validés ;
- pagine par curseur ;
- réessaie de façon bornée sur 429, 5xx et timeouts (respecte Retry-After) ;
- met en cache les pages sur disque ;
- ne journalise ni ne stocke jamais la clé API.
"""

import hashlib
import html
import json
import logging
import re
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx

from ..dedup import normalize_doi
from ..models import AccessStatus, Paper, SearchFilters

log = logging.getLogger(__name__)

MAX_PER_PAGE = 100  # maximum autorisé par OpenAlex
RETRY_STATUS = {429, 500, 502, 503, 504}
# OpenAlex masque par défaut les travaux rétractés ou retirés ("pulled"). On les demande
# explicitement pour pouvoir les tracer (F04) ; la collecte les exclut ensuite de l'analyse.
# Tri demandé à OpenAlex : les plus cités d'abord, le plus récent en cas d'égalité.
SORT = "cited_by_count:desc,publication_date:desc"
EXTRA_PARAMS = {"include_pulled": "true", "sort": SORT}


class OpenAlexError(RuntimeError):
    """Échec définitif d'une requête après les tentatives autorisées."""


def build_filter(f: SearchFilters) -> str:
    parts = [
        f"title_and_abstract.search:{f.expression}",
        f"publication_year:{f.year_start}-{f.year_end}",
        "is_paratext:false",
        # Obligatoires dans tous les cas, et revérifiés à la réception.
        "has_abstract:true",
        f"cited_by_count:>{f.required_citations - 1}",
    ]
    if f.types:
        parts.append("type:" + "|".join(f.types))
    if f.languages:
        parts.append("language:" + "|".join(f.languages))
    return ",".join(parts)


_BLOCK_TAG = re.compile(r"</?(?:jats:)?(?:p|br|sec|title)\b[^<>]{0,200}>", re.IGNORECASE)
_INLINE_TAG = re.compile(r"</?(?:jats:)?(?:i|b|u|em|strong|sub|sup|italic|bold|span|scp|sc|inline-formula|tex-math|"
                         r"math|mi|mn|mo|mrow|msub|msup|mml:[a-z]+)\b[^<>]{0,200}>", re.IGNORECASE)
_HEADING = re.compile(r"^abstract\s*(?::|(?=(?:background|objectives?|purpose|introduction|motivation|context|aims?)\b))",
                      re.IGNORECASE)
_PLACEHOLDERS = {"", "abstract", "n a", "na", "none", "null", "not available", "unavailable", "not applicable",
                 "no abstract", "abstract unavailable", "abstract not available", "no abstract available"}
_PLACEHOLDER = re.compile(r"\b(no abstract|abstract (is )?(not (yet )?available|unavailable|not provided))\b")


def clean_text(text: str | None) -> str:
    """Balises HTML/JATS connues retirées, entités décodées, espaces normalisés (« p < 0.05 » est conservé)."""
    text = html.unescape(text or "")
    text = _INLINE_TAG.sub("", _BLOCK_TAG.sub(" ", text))
    return " ".join(text.split())


def valid_abstract(text: str | None) -> str | None:
    """Résumé nettoyé, ou None s'il est absent, vide ou remplacé par un texte générique."""
    cleaned = _HEADING.sub("", clean_text(text)).strip()
    plain = " ".join(re.findall(r"[a-z0-9]+", cleaned.lower()))
    if plain in _PLACEHOLDERS or (len(cleaned) < 160 and _PLACEHOLDER.search(plain)):
        return None
    if not any(c.isalpha() for c in cleaned):
        return None
    return cleaned


def reconstruct_abstract(inverted: dict[str, list[int]] | None) -> str | None:
    if not inverted:
        return None
    positions: dict[int, str] = {}
    for word, idxs in inverted.items():
        for i in idxs:
            positions[i] = word
    text = " ".join(positions[i] for i in sorted(positions))
    return text or None


def classify_access(work: dict[str, Any], abstract: str | None) -> AccessStatus:
    """F03. Une version ouverte n'est retenue que si OpenAlex indique une localisation exploitable."""
    oa = work.get("open_access") or {}
    best = work.get("best_oa_location") or {}
    if oa.get("is_oa") and (best.get("pdf_url") or best.get("landing_page_url") or oa.get("oa_url")):
        return AccessStatus.FULL_TEXT
    if abstract:
        return AccessStatus.ABSTRACT_ONLY
    return AccessStatus.METADATA_ONLY


def oa_pdf_urls(work: dict[str, Any]) -> list[str]:
    """Toutes les copies PDF ouvertes connues d'OpenAlex (éditeur, dépôts, archives), meilleure d'abord."""
    urls = [(work.get("best_oa_location") or {}).get("pdf_url")]
    urls += [loc.get("pdf_url") for loc in work.get("locations") or [] if loc.get("is_oa")]
    return list(dict.fromkeys(u for u in urls if u))


def work_keywords(work: dict[str, Any]) -> list[str]:
    """Mots-clés qu'OpenAlex attribue à l'article, dans l'ordre de la source, sans doublon."""
    names = (" ".join(str((k or {}).get("display_name") or "").split()) for k in work.get("keywords") or [])
    return list(dict.fromkeys(n for n in names if n))


def parse_work(work: dict[str, Any], rank: int, retrieved_at: datetime) -> Paper:
    abstract = valid_abstract(reconstruct_abstract(work.get("abstract_inverted_index")))
    oa = work.get("open_access") or {}
    best = work.get("best_oa_location") or {}
    primary = work.get("primary_location") or {}
    loc = best or primary
    source = (primary.get("source") or {})
    ids = {k: str(v) for k, v in (work.get("ids") or {}).items() if v}
    doi = normalize_doi(work.get("doi"))
    wtype = work.get("type")
    is_preprint = wtype == "preprint" or (doi or "").startswith("10.48550/arxiv")

    return Paper(
        openalex_id=str(work["id"]).rsplit("/", 1)[-1],
        doi=doi,
        title=clean_text(work.get("title") or work.get("display_name")),
        publication_year=int(work["publication_year"]),
        publication_date=work.get("publication_date"),
        type=wtype,
        language=work.get("language"),
        venue=source.get("display_name"),
        authors=[
            a["author"]["display_name"]
            for a in work.get("authorships") or []
            if (a.get("author") or {}).get("display_name")
        ],
        cited_by_count=int(work.get("cited_by_count") or 0),
        abstract=abstract,
        keywords=work_keywords(work),
        access_status=classify_access(work, abstract),
        oa_status=oa.get("oa_status"),
        oa_url=oa.get("oa_url"),
        pdf_url=best.get("pdf_url"),
        oa_pdf_urls=oa_pdf_urls(work),
        license=loc.get("license"),
        version=loc.get("version"),
        landing_page_url=primary.get("landing_page_url") or loc.get("landing_page_url"),
        is_retracted=bool(work.get("is_retracted")),
        is_pulled=bool(work.get("is_pulled")),
        pull_notices=[
            f"{n.get('link_type')}:{str(n.get('id', '')).rsplit('/', 1)[-1]}"
            for n in work.get("pull_notice_works") or []
        ],
        is_preprint=is_preprint,
        source_ids=ids,
        rank=rank,
        retrieved_at=retrieved_at,
    )


@dataclass
class Page:
    results: list[dict[str, Any]]
    next_cursor: str | None
    total_count: int | None
    cost_usd: float
    from_cache: bool


@dataclass
class OpenAlexClient:
    base_url: str = "https://api.openalex.org"
    api_key: str | None = None
    mailto: str | None = None
    timeout_s: float = 30.0
    max_retries: int = 4
    cache_dir: Path | None = None
    cache_ttl_hours: float = 24.0
    transport: httpx.BaseTransport | None = None
    sleep: Callable[[float], None] = time.sleep
    _http: httpx.Client = field(init=False, repr=False)

    def __post_init__(self) -> None:
        self._http = httpx.Client(
            base_url=self.base_url,
            timeout=self.timeout_s,
            transport=self.transport,
            headers={"User-Agent": "SciForecast-AI/0.1" + (f" (mailto:{self.mailto})" if self.mailto else "")},
        )

    def close(self) -> None:
        self._http.close()

    def __enter__(self) -> "OpenAlexClient":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    # --- cache -----------------------------------------------------------
    def _cache_path(self, params: dict[str, Any]) -> Path | None:
        if not self.cache_dir:
            return None
        key = json.dumps(params, sort_keys=True)  # params publics : la clé API n'y figure pas
        return self.cache_dir / (hashlib.sha256(key.encode()).hexdigest() + ".json")

    def _cache_get(self, params: dict[str, Any]) -> dict[str, Any] | None:
        path = self._cache_path(params)
        if not path or not path.exists() or self.cache_ttl_hours <= 0:
            return None
        age_h = (time.time() - path.stat().st_mtime) / 3600
        if age_h > self.cache_ttl_hours:
            return None
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None

    def _cache_put(self, params: dict[str, Any], data: dict[str, Any]) -> None:
        path = self._cache_path(params)
        if not path:
            return
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data), encoding="utf-8")

    # --- HTTP ------------------------------------------------------------
    def _get(self, path: str, params: dict[str, Any]) -> dict[str, Any]:
        query = dict(params)
        if self.mailto:
            query["mailto"] = self.mailto
        if self.api_key:
            query["api_key"] = self.api_key

        last_error = "erreur inconnue"
        for attempt in range(self.max_retries + 1):
            try:
                resp = self._http.get(path, params=query)
            except httpx.TransportError as exc:
                last_error = f"{type(exc).__name__}"
            else:
                if resp.status_code == 200:
                    try:
                        return resp.json()
                    except ValueError:
                        last_error = "réponse JSON invalide"
                elif resp.status_code in RETRY_STATUS:
                    last_error = f"HTTP {resp.status_code}"
                    retry_after = resp.headers.get("Retry-After")
                    if retry_after and retry_after.isdigit() and attempt < self.max_retries:
                        self.sleep(min(float(retry_after), 60.0))
                        continue
                else:
                    raise OpenAlexError(f"HTTP {resp.status_code} : {resp.text[:300]}")
            if attempt < self.max_retries:
                delay = min(2.0 ** attempt, 30.0)
                log.warning("OpenAlex %s, nouvelle tentative %d/%d dans %.0fs", last_error, attempt + 1, self.max_retries, delay)
                self.sleep(delay)
        raise OpenAlexError(f"échec après {self.max_retries + 1} tentatives : {last_error}")

    def fetch_page(self, filter_str: str, cursor: str, per_page: int) -> Page:
        params = {"filter": filter_str, "cursor": cursor, "per_page": per_page, **EXTRA_PARAMS}
        data = self._cache_get(params)
        from_cache = data is not None
        if data is None:
            data = self._get("/works", params)
            self._cache_put(params, data)
        meta = data.get("meta") or {}
        return Page(
            results=data.get("results") or [],
            next_cursor=meta.get("next_cursor"),
            total_count=meta.get("count"),
            cost_usd=0.0 if from_cache else float(meta.get("cost_usd") or 0.0),
            from_cache=from_cache,
        )

    def autocomplete(self, entity: str, q: str) -> list[dict[str, Any]]:
        """Complétion d'un début de saisie (gratuite chez OpenAlex), ex. entity="keywords"."""
        return self._get(f"/autocomplete/{entity}", {"q": q}).get("results") or []

    def get_oa_pdf_urls(self, openalex_id: str) -> list[str]:
        """Consultation d'un article par identifiant (gratuite chez OpenAlex)."""
        work = self._get(f"/works/{openalex_id}", {"select": "id,best_oa_location,locations"})
        return oa_pdf_urls(work)

    def get_keywords(self, openalex_id: str) -> list[str]:
        """Mots-clés d'un article, consulté par identifiant (gratuit chez OpenAlex)."""
        return work_keywords(self._get(f"/works/{openalex_id}", {"select": "id,keywords"}))

    def iter_pages(self, filter_str: str, per_page: int = MAX_PER_PAGE) -> Iterator[Page]:
        cursor: str | None = "*"
        while cursor:
            page = self.fetch_page(filter_str, cursor, per_page)
            yield page
            if not page.results:
                return
            cursor = page.next_cursor


def now_utc() -> datetime:
    return datetime.now(timezone.utc)
