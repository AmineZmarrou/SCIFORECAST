"""Séries temporelles de publications (module 6 ; F13).

Trois comptes annuels sont lus dans OpenAlex (une requête group_by chacun, sans télécharger d'articles) :
- `xai`       : travaux qui répondent à la requête pilote (tous domaines) ;
- `xai_in_ai` : même requête, restreinte à la sous-discipline « Artificial Intelligence » (1702) ;
- `ai`        : tous les travaux de cette sous-discipline ;
- `all`       : tous les travaux (mêmes filtres de type et de langue), pour mesurer la couverture de la source.

L'indicateur principal est la PART `xai_in_ai / ai` : elle neutralise l'essentiel des changements de
couverture d'OpenAlex, qui touchent numérateur et dénominateur. Les comptes bruts sont rapportés mais
ne servent pas à prévoir.

Années signalées (F13) :
- l'année en cours est incomplète (indexation en cours) : exclue des modèles ;
- une année où le total `all` varie de plus de COVERAGE_JUMP par rapport à l'année précédente est marquée
  « rupture de couverture » ;
- les comptes sont ceux d'aujourd'hui : OpenAlex révise ses données, donc la valeur d'une année n'est pas
  celle qu'on aurait vue à l'époque (limite pour les tests historiques, F17).
"""

from datetime import date, datetime, timezone

from pydantic import BaseModel, Field

from ..connectors.openalex import OpenAlexClient, OpenAlexError
from ..topics import XAI, TopicProfile

AI_SUBFIELD = XAI.reference_subfield
COVERAGE_JUMP = 0.12   # +12 % de travaux toutes disciplines en un an : on soupçonne un changement de couverture
DENOMINATOR_JUMP = 0.20  # ±20 % sur le dénominateur de référence en un an : rupture probable de la part
BASE_FILTER = "is_paratext:false,type:article|preprint|review,language:en"
def series_filters(profile: TopicProfile = XAI) -> dict[str, str]:
    """Filtres des quatre séries. Les clés gardent leurs noms du pilote pour la compatibilité des fichiers :
    « xai » = sujet étudié, « xai_in_ai » = sujet dans la sous-discipline de référence, « ai » = référence."""
    q, ref = profile.query, profile.reference_subfield
    return {
        "xai": f"title_and_abstract.search:{q},{BASE_FILTER}",
        "xai_in_ai": f"title_and_abstract.search:{q},primary_topic.subfield.id:{ref},{BASE_FILTER}",
        "ai": f"primary_topic.subfield.id:{ref},{BASE_FILTER}",
        "all": BASE_FILTER,
    }


SERIES_FILTERS = series_filters(XAI)


class PeriodComparison(BaseModel):
    until: date
    previous_until: date
    previous_subject: int
    previous_total: int


class YearPoint(BaseModel):
    comparison: PeriodComparison | None = None
    year: int
    counts: dict[str, int]
    share: float | None          # xai_in_ai / ai
    share_all: float | None = None  # xai / all (contrôle indépendant de la sous-discipline de référence)
    complete: bool
    coverage_change: float | None  # variation relative du total `all` par rapport à l'année précédente
    coverage_break: bool
    denominator_change: float | None = None  # variation relative du dénominateur `ai` sur un an
    denominator_break: bool = False


class TrendSeries(BaseModel):
    query: str
    year_start: int
    year_end: int
    filters: dict[str, str]
    points: list[YearPoint]
    retrieved_at: datetime
    cost_usd: float = 0.0
    notes: list[str] = Field(default_factory=list)

    def complete_points(self) -> list[YearPoint]:
        return [p for p in self.points if p.complete and p.share is not None]


def fetch_counts(client: OpenAlexClient, flt: str) -> tuple[dict[int, int], float]:
    data = client._get("/works", {"filter": flt, "group_by": "publication_year"})
    counts = {int(g["key"]): int(g["count"]) for g in data.get("group_by") or [] if str(g.get("key")).isdigit()}
    return counts, float((data.get("meta") or {}).get("cost_usd") or 0.0)


def build_series(raw: dict[str, dict[int, int]], year_start: int, year_end: int, today: date,
                 cost: float = 0.0, profile: TopicProfile = XAI) -> TrendSeries:
    filters = series_filters(profile)
    points = []
    prev_all = None
    prev_ai = None
    for y in range(year_start, year_end + 1):
        counts = {name: raw[name].get(y, 0) for name in filters}
        share = counts["xai_in_ai"] / counts["ai"] if counts["ai"] else None
        share_all = counts["xai"] / counts["all"] if counts["all"] else None
        change = (counts["all"] / prev_all - 1) if prev_all else None
        denom_change = (counts["ai"] / prev_ai - 1) if prev_ai else None
        complete = y < today.year
        points.append(YearPoint(
            year=y, counts=counts, share=share, share_all=share_all, complete=complete,
            coverage_change=change,
            coverage_break=bool(complete and change is not None and abs(change) > COVERAGE_JUMP),
            denominator_change=denom_change,
            denominator_break=bool(complete and denom_change is not None and abs(denom_change) > DENOMINATOR_JUMP),
        ))
        prev_all = counts["all"] or None
        prev_ai = counts["ai"] or None
    notes = [f"{today.year} incomplète au {today.isoformat()} : exclue des modèles."] if year_end >= today.year else []
    notes += [f"{p.year} : total OpenAlex {p.coverage_change:+.0%} sur un an, rupture de couverture probable ; "
              "les comptes bruts de cette année ne sont pas comparables aux précédents." for p in points if p.coverage_break]
    notes += [f"{p.year} : dénominateur de référence {p.denominator_change:+.0%} sur un an, "
              "variation forte de la sous-discipline qui peut fausser la part." for p in points if p.denominator_break]
    notes.append("Comptes lus aujourd'hui : OpenAlex révise ses données. Ce ne sont pas les valeurs visibles à "
                 "l'époque (limite pour les tests historiques).")
    return TrendSeries(query=profile.query, year_start=year_start, year_end=year_end, filters=filters,
                       points=points, retrieved_at=datetime.now(timezone.utc), cost_usd=cost, notes=notes)


def collect_series(client: OpenAlexClient, year_start: int, year_end: int, today: date | None = None,
                   profile: TopicProfile = XAI) -> TrendSeries:
    today = today or date.today()
    year_end = min(year_end, today.year)
    if year_start > year_end:
        raise ValueError("La période ne contient aucune année disponible.")
    raw, cost = {}, 0.0
    filters = series_filters(profile)
    period = f"publication_year:{year_start}-{year_end}"
    if year_end == today.year:
        period = f"from_publication_date:{year_start}-01-01,to_publication_date:{today}"
    for name, flt in filters.items():
        raw[name], c = fetch_counts(client, f"{flt},{period}")
        cost += c
    series = build_series(raw, year_start, year_end, today, cost, profile)
    if year_start < today.year == year_end:
        try:
            previous = today.replace(year=today.year - 1)
        except ValueError:  # 29 février
            previous = date(today.year - 1, 2, 28)
        counts = {}
        try:
            for key in ("ai", "xai_in_ai"):
                grouped, c = fetch_counts(client, f"{filters[key]},from_publication_date:{previous.year}-01-01,"
                                           f"to_publication_date:{previous}")
                series.cost_usd += c
                counts[key] = grouped.get(previous.year)
        except OpenAlexError:
            series.notes.append("Comparaison à dates égales indisponible.")
            return series
        if counts["ai"] and counts["xai_in_ai"] is not None and 0 <= counts["xai_in_ai"] <= counts["ai"]:
            series.points[-1].comparison = PeriodComparison(
                until=today, previous_until=previous, previous_subject=counts["xai_in_ai"], previous_total=counts["ai"])
    return series
