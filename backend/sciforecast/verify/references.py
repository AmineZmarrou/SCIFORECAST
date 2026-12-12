"""Existence des références et rétractations (F16), avec des services gratuits.

- Crossref (`api.crossref.org/works/{doi}`) : le DOI existe-t-il, et ses métadonnées (titre, année)
  correspondent-elles à celles d'OpenAlex ?
- doi.org (`/api/handles/{doi}`) : pour les DOI que Crossref ne gère pas (arXiv, Zenodo… chez DataCite),
  on vérifie seulement que le DOI est enregistré ; les métadonnées ne sont pas comparées.
- Avis de rétractation : Crossref `works?filter=updates:{doi}` (avis liés au DOI, dont la base Retraction
  Watch intégrée à Crossref), en plus du drapeau `is_retracted` d'OpenAlex.

Les réponses sont mises en cache sur disque. Les DOI viennent d'OpenAlex : ils sont validés par une
expression régulière et encodés avant d'entrer dans une URL.
"""

import hashlib
import json
import re
import time
import unicodedata
from pathlib import Path
from typing import Literal
from urllib.parse import quote

import httpx
from pydantic import BaseModel

DOI_RE = re.compile(r"^10\.\d{4,9}/\S+$")
TITLE_MIN = 0.6        # similarité minimale des titres (mots communs / mots du plus court)
YEAR_TOLERANCE = 1     # préprint puis publication, année en ligne et année du volume
NOTICE_TYPES = {"retraction", "withdrawal", "removal", "expression_of_concern", "correction", "erratum",
                "partial_retraction"}
SERIOUS = {"retraction", "withdrawal", "removal", "partial_retraction", "expression_of_concern"}

Status = Literal["vérifiée", "existe (métadonnées non comparées)", "métadonnées différentes", "introuvable",
                 "sans DOI", "erreur"]


class RefCheck(BaseModel):
    openalex_id: str
    doi: str | None
    status: Status
    source: str | None = None             # crossref, doi.org
    title_similarity: float | None = None
    registry_year: int | None = None
    openalex_year: int | None = None
    notices: list[dict] = []              # {"doi", "type"} des avis liés
    openalex_retracted: bool = False
    detail: str = ""

    @property
    def retraction_flag(self) -> bool:
        return self.openalex_retracted or any(n["type"] in SERIOUS for n in self.notices)


def normalize_doi(doi: str | None) -> str | None:
    if not doi:
        return None
    d = re.sub(r"^(https?://(dx\.)?doi\.org/|doi:)", "", doi.strip(), flags=re.IGNORECASE).lower()
    return d if DOI_RE.match(d) else None


def _words(text: str) -> set[str]:
    t = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode().lower()
    return {w for w in re.findall(r"[a-z0-9]+", t) if len(w) > 2}


def title_similarity(a: str, b: str) -> float:
    wa, wb = _words(a), _words(b)
    if not wa or not wb:
        return 0.0
    return len(wa & wb) / min(len(wa), len(wb))


class RegistryClient:
    def __init__(self, cache_dir: Path | None = None, mailto: str | None = None, timeout_s: float = 20,
                 transport: httpx.BaseTransport | None = None, pause_s: float = 0.2, sleep=time.sleep) -> None:
        agent = "SciForecastAI/0.1" + (f" (mailto:{mailto})" if mailto else "")
        self.http = httpx.Client(timeout=timeout_s, headers={"User-Agent": agent}, transport=transport,
                                 follow_redirects=False)
        self.cache = cache_dir
        self.pause, self.sleep = pause_s, sleep
        if cache_dir:
            cache_dir.mkdir(parents=True, exist_ok=True)

    def close(self) -> None:
        self.http.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def get(self, url: str) -> tuple[int, dict | None]:
        """(code HTTP, JSON ou None). Les réponses 200 et 404 sont mises en cache."""
        key = self.cache / (hashlib.sha256(url.encode()).hexdigest()[:24] + ".json") if self.cache else None
        if key and key.exists():
            c = json.loads(key.read_text(encoding="utf-8"))
            return c["status"], c["body"]
        for attempt in range(3):
            try:
                r = self.http.get(url)
            except httpx.HTTPError:
                if attempt == 2:
                    raise
                self.sleep(2 * (attempt + 1))
                continue
            if r.status_code in (429, 500, 502, 503, 504) and attempt < 2:
                self.sleep(2 * (attempt + 1))
                continue
            break
        self.sleep(self.pause)
        body = r.json() if r.status_code == 200 and "json" in r.headers.get("content-type", "") else None
        if key and r.status_code in (200, 404):
            key.write_text(json.dumps({"status": r.status_code, "body": body}), encoding="utf-8")
        return r.status_code, body


def check_reference(paper: dict, client: RegistryClient) -> RefCheck:
    base = {"openalex_id": paper["openalex_id"], "openalex_year": paper.get("publication_year"),
            "openalex_retracted": bool(paper.get("is_retracted"))}
    doi = normalize_doi(paper.get("doi"))
    if not doi:
        return RefCheck(doi=paper.get("doi"), status="sans DOI", detail="aucun DOI dans OpenAlex", **base)
    enc = quote(doi, safe="/")
    try:
        code, body = client.get(f"https://api.crossref.org/works/{enc}")
        notices = []
        if code == 200 and body:
            m = body["message"]
            title = (m.get("title") or [""])[0]
            sim = title_similarity(title, paper.get("title") or "")
            parts = (m.get("issued") or {}).get("date-parts") or [[None]]
            year = parts[0][0] if parts and parts[0] else None
            ncode, nbody = client.get(f"https://api.crossref.org/works?filter=updates:{enc}&rows=20")
            for item in ((nbody or {}).get("message") or {}).get("items") or []:
                for u in item.get("update-to") or []:
                    if (u.get("DOI") or "").lower() == doi and u.get("type") in NOTICE_TYPES:
                        notices.append({"doi": item.get("DOI"), "type": u["type"]})
            year_ok = year is None or base["openalex_year"] is None or abs(year - base["openalex_year"]) <= YEAR_TOLERANCE
            ok = sim >= TITLE_MIN and year_ok
            detail = "" if ok else (f"titre semblable à {sim:.0%}" if sim < TITLE_MIN else "") + \
                (f" année {year} contre {base['openalex_year']}" if not year_ok else "")
            return RefCheck(doi=doi, status="vérifiée" if ok else "métadonnées différentes", source="crossref",
                            title_similarity=round(sim, 3), registry_year=year, notices=notices,
                            detail=detail.strip(), **base)
        if code == 404:
            hcode, hbody = client.get(f"https://doi.org/api/handles/{enc}")
            if hcode == 200 and hbody and hbody.get("responseCode") == 1:
                return RefCheck(doi=doi, status="existe (métadonnées non comparées)", source="doi.org",
                                detail="DOI enregistré hors Crossref (ex. DataCite)", **base)
            return RefCheck(doi=doi, status="introuvable", source="doi.org",
                            detail="ni Crossref ni doi.org ne connaissent ce DOI", **base)
        return RefCheck(doi=doi, status="erreur", source="crossref", detail=f"HTTP {code}", **base)
    except httpx.HTTPError as exc:
        return RefCheck(doi=doi, status="erreur", detail=type(exc).__name__, **base)
