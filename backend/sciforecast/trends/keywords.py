"""Évolution des sous-thèmes et mots-clés émergents de la XAI (module 6 ; F13).

Pour chaque période, deux requêtes OpenAlex groupées sur les travaux XAI : par mot-clé (`keywords.id`) et par
sujet principal (`primary_topic.id`). La part d'un mot-clé = travaux qui le portent / travaux XAI de la période.
Les parts neutralisent l'essentiel des changements de couverture (même raison qu'en series.py).

Troncature : OpenAlex ne renvoie que les GROUP_LIMIT premiers groupes. Un groupe absent d'une liste tronquée
n'y vaut pas 0 : son compte est au plus le plus petit compte renvoyé (borne haute). Les rapports sont donc
calculés de façon PRUDENTE :
- émergence : borne haute au départ, valeur observée à l'arrivée -> croissance jamais surestimée ;
- recul : valeur observée au départ, borne haute à l'arrivée -> recul jamais surestimé.

Petits effectifs : un groupe absent au départ n'est dit « nouveau » que si, à part constante, il aurait dû y
compter au moins MIN_EXPECTED travaux. Sinon le départ est « trop peu de données » et rien n'est conclu.

Émergent : part multipliée par au moins EMERGING_RATIO, avec au moins MIN_COUNT travaux à l'arrivée.
En recul : part au moins divisée par EMERGING_RATIO, avec au moins 2 % des travaux ET MIN_DECLINE_COUNT travaux
au départ (sinon, pour un petit sujet, passer de 3 travaux à 0 serait lu comme un recul).
Les mots-clés qui reformulent la requête (« explainable AI »…) sont exclus.
"""

from pydantic import BaseModel

from ..connectors.openalex import OpenAlexClient
from ..topics import XAI, TopicProfile
from .series import series_filters

GROUP_LIMIT = 200
EMERGING_RATIO = 2.0
MIN_COUNT = 30
MIN_DECLINE_COUNT = 10  # travaux au départ pour parler de recul (petits sujets : 3 -> 0 n'est que du bruit)
MIN_EXPECTED = 5
QUERY_KEYWORDS = set(XAI.excluded_keywords)
def periods_for(last_complete: int) -> list[tuple[int, int]]:
    """Trois ans, deux ans, deux ans, puis la dernière année complète : mêmes durées chaque année."""
    l = last_complete
    return [(l - 7, l - 5), (l - 4, l - 3), (l - 2, l - 1), (l, l)]


PERIODS = periods_for(2025)  # périodes du pilote J4 (calcul de décembre 2026)


class GroupCount(BaseModel):
    key: str
    label: str
    count: int


class PeriodGroups(BaseModel):
    start: int
    end: int
    total: int                 # travaux XAI de la période
    groups: list[GroupCount]
    truncated: bool            # vrai si OpenAlex a coupé la liste à GROUP_LIMIT

    @property
    def label(self) -> str:
        return str(self.start) if self.start == self.end else f"{self.start}-{self.end}"

    @property
    def floor(self) -> int:
        """Borne haute du compte d'un groupe absent de la liste (0 si la liste est complète)."""
        return min((g.count for g in self.groups), default=0) if self.truncated else 0

    def count(self, key: str) -> int | None:
        g = next((x for x in self.groups if x.key == key), None)
        return g.count if g else None


class Trend(BaseModel):
    key: str
    label: str
    shares: dict[str, float | None]   # part observée par période ; None = absent de la liste
    start_count: int | None
    end_count: int | None
    start_total: int
    end_total: int
    start_floor: int
    end_floor: int

    def _share(self, count: int | None, floor: int, total: int, high: bool) -> float:
        if count is not None:
            return count / total if total else 0.0
        return (floor / total if total else 0.0) if high else 0.0

    @property
    def growth(self) -> float | None:
        """Rapport prudent pour l'émergence (borne haute au départ). None = départ nul et liste complète."""
        start = self._share(self.start_count, self.start_floor, self.start_total, high=True)
        end = self._share(self.end_count, self.end_floor, self.end_total, high=False)
        return end / start if start else None

    @property
    def decline(self) -> float | None:
        """Rapport prudent pour le recul (borne haute à l'arrivée). None = départ absent."""
        if self.start_count is None or not self.start_total:
            return None
        start = self.start_count / self.start_total
        end = self._share(self.end_count, self.end_floor, self.end_total, high=True)
        return end / start if start else None

    @property
    def expected_start(self) -> float:
        """Travaux attendus au départ si la part d'arrivée avait été la même."""
        end = self._share(self.end_count, self.end_floor, self.end_total, high=False)
        return end * self.start_total

    @property
    def status(self) -> str:
        if self.start_count is not None:
            return "observé"
        if self.expected_start < MIN_EXPECTED:
            return "trop peu de données au départ"
        return "absent au départ (borne)" if self.start_floor else "nouveau"


def _short(key: str) -> str:
    return key.rstrip("/").rsplit("/", 1)[-1]


def fetch_groups(client: OpenAlexClient, dimension: str, start: int, end: int,
                 profile: TopicProfile = XAI) -> PeriodGroups:
    flt = f"{series_filters(profile)['xai']},publication_year:{start}-{end}"
    data = client._get("/works", {"filter": flt, "group_by": dimension, "per_page": GROUP_LIMIT})
    totals = client._get("/works", {"filter": flt, "per_page": 1})
    groups = [GroupCount(key=_short(str(g["key"])), label=str(g.get("key_display_name") or g["key"]), count=int(g["count"]))
              for g in data.get("group_by") or [] if g.get("key")]
    return PeriodGroups(start=start, end=end, total=int((totals.get("meta") or {}).get("count") or 0),
                        groups=groups, truncated=len(groups) >= GROUP_LIMIT)


def compute_trends(periods: list[PeriodGroups], start_idx: int, end_idx: int,
                   exclude: set[str] = frozenset()) -> list[Trend]:
    first, last = periods[start_idx], periods[end_idx]
    labels = {g.key: g.label for p in periods for g in p.groups}
    out = []
    # Singulier et pluriel : « deep-neural-network » reformule « deep neural networks ».
    excluded = {e.rstrip("s") for e in exclude}
    for key, label in labels.items():
        if key in exclude or key.rstrip("s") in excluded:
            continue
        out.append(Trend(
            key=key, label=label,
            shares={p.label: (p.count(key) / p.total if p.count(key) is not None and p.total else None) for p in periods},
            start_count=first.count(key), end_count=last.count(key), start_total=first.total, end_total=last.total,
            start_floor=first.floor, end_floor=last.floor))
    return out


def emerging(trends: list[Trend], ratio: float = EMERGING_RATIO, min_count: int = MIN_COUNT) -> list[Trend]:
    keep = [t for t in trends if (t.end_count or 0) >= min_count and t.status != "trop peu de données au départ"
            and (t.growth is None or t.growth >= ratio)]
    return sorted(keep, key=lambda t: (t.growth is not None, -(t.growth or 0), -(t.end_count or 0)))


def declining(trends: list[Trend], ratio: float = EMERGING_RATIO, min_start: float = 0.02,
              min_count: int = MIN_DECLINE_COUNT) -> list[Trend]:
    keep = [t for t in trends if t.start_count is not None and t.start_count >= min_count and t.start_total
            and t.start_count / t.start_total >= min_start and t.decline is not None and t.decline <= 1 / ratio]
    return sorted(keep, key=lambda t: t.decline)


def undecided(trends: list[Trend], min_count: int = MIN_COUNT) -> list[Trend]:
    """Groupes importants à l'arrivée mais sur lesquels le départ ne permet pas de conclure (petits effectifs)."""
    return sorted([t for t in trends if (t.end_count or 0) >= min_count and t.status == "trop peu de données au départ"],
                  key=lambda t: -(t.end_count or 0))
