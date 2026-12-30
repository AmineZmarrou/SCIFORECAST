"""Compte les publications du sujet pilote par année, sans télécharger les articles.

Usage : python scripts/trends/count_by_year.py
Une seule requête OpenAlex avec group_by=publication_year.
"""

import httpx

from sciforecast.config import PILOT_QUERY, PILOT_YEAR_END, PILOT_YEAR_START, get_settings
from sciforecast.connectors.openalex import build_filter
from sciforecast.models import SearchFilters

settings = get_settings()
flt = build_filter(SearchFilters(query=PILOT_QUERY, year_start=PILOT_YEAR_START, year_end=PILOT_YEAR_END))
params = {"filter": flt, "group_by": "publication_year"}
if settings.openalex_api_key:
    params["api_key"] = settings.openalex_api_key.get_secret_value()

data = httpx.get(f"{settings.openalex_base_url}/works", params=params, timeout=30).json()
rows = sorted(data["group_by"], key=lambda g: g["key"])
for g in rows:
    print(f"{g['key']}  {g['count']:>6}  {'#' * (g['count'] // 150)}")
print(f"total {sum(g['count'] for g in rows)} | 1 requête | coût {data['meta'].get('cost_usd')} $")
