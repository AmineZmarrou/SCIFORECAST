"""J4 : mots-clés émergents (F13), troncature et petits effectifs pris en compte."""

import httpx
import pytest

from sciforecast.connectors.openalex import OpenAlexClient
from sciforecast.trends.keywords import (
    GROUP_LIMIT, GroupCount, PeriodGroups, compute_trends, declining, emerging, fetch_groups, undecided,
)


def period(start, end, total, groups, truncated=False):
    return PeriodGroups(start=start, end=end, total=total, truncated=truncated,
                        groups=[GroupCount(key=k, label=k.replace("-", " "), count=c) for k, c in groups.items()])


P1 = period(2018, 2020, 1000, {"explainable-ai": 900, "shap": 50, "saliency": 200, "trust": 100, "lime": 80},
            truncated=True)
P2 = period(2023, 2024, 5000, {"explainable-ai": 4500, "shap": 1000, "saliency": 250, "llm": 400, "trust": 500,
                               "rare": 60, "lime": 70}, truncated=True)


def trends(p1=P1, p2=P2):
    return {t.key: t for t in compute_trends([p1, p2], 0, 1, exclude={"explainable-ai"})}


def test_shares_and_ratios():
    t = trends()
    assert "explainable-ai" not in t
    assert t["shap"].shares == {"2018-2020": 0.05, "2023-2024": 0.2} and t["shap"].growth == pytest.approx(4.0)
    assert t["trust"].growth == pytest.approx(1.0) and t["saliency"].decline == pytest.approx(0.25)


def test_absent_start_uses_upper_bound_when_truncated():
    llm = trends()["llm"]
    assert llm.start_count is None and llm.status == "absent au départ (borne)"
    assert llm.growth == pytest.approx(0.08 / 0.05)  # 50 = plus petit compte au départ : croissance prudente


def test_absent_end_is_not_zero_when_truncated():
    """Un mot-clé sorti de la liste tronquée n'est pas à 0 % : recul calculé avec la borne haute."""
    p2 = P2.model_copy(update={"groups": [g for g in P2.groups if g.key != "trust"]})
    t = trends(p2=p2)["trust"]
    assert t.end_count is None and t.decline == pytest.approx((60 / 5000) / 0.1)  # borne : plus petit compte = 60
    assert "trust" in [x.key for x in declining(list(trends(p2=p2).values()))]


def test_new_only_when_enough_expected_at_start():
    p1 = P1.model_copy(update={"truncated": False})
    t = trends(p1=p1)
    assert t["llm"].status == "nouveau" and t["llm"].growth is None  # 400/5000 × 1000 = 80 attendus
    assert t["rare"].status == "nouveau"                             # 60/5000 × 1000 = 12 attendus >= 5
    assert t["rare"].expected_start == pytest.approx(12.0)


def test_small_start_sample_blocks_conclusion():
    p1 = period(2018, 2020, 100, {"shap": 5}, truncated=False)
    t = {x.key: x for x in compute_trends([p1, P2], 0, 1)}
    assert t["rare"].expected_start == pytest.approx(1.2) and t["rare"].status == "trop peu de données au départ"
    assert "rare" not in [x.key for x in emerging(list(t.values()))]
    assert "rare" in [x.key for x in undecided(list(t.values()))]


def test_emerging_and_declining_lists():
    ts = list(trends().values())
    assert [x.key for x in emerging(ts)] == ["shap"]  # llm : x1,6 seulement avec la borne prudente
    assert [x.key for x in declining(ts)] == ["lime", "saliency"]  # 8 % -> 1,4 % ; 20 % -> 5 %
    assert emerging(ts, min_count=2000) == []


def test_fetch_groups_marks_truncation():
    def handler(req):
        if "group_by" in req.url.params:
            assert req.url.params["per_page"] == str(GROUP_LIMIT)
            groups = [{"key": f"https://openalex.org/keywords/k{i}", "key_display_name": f"k{i}", "count": 300 - i}
                      for i in range(GROUP_LIMIT)]
            return httpx.Response(200, json={"meta": {}, "results": [], "group_by": groups})
        return httpx.Response(200, json={"meta": {"count": 1234}, "results": []})

    with OpenAlexClient(transport=httpx.MockTransport(handler), sleep=lambda s: None) as c:
        p = fetch_groups(c, "keywords.id", 2018, 2020)
    assert p.total == 1234 and p.truncated and p.groups[0].key == "k0" and p.floor == 300 - GROUP_LIMIT + 1
    assert p.label == "2018-2020"


def test_choice_reason_distinguishes_untested_from_beaten():
    from sciforecast.trends.models import choice_reason

    assert "bat la baseline" in choice_reason("drift", True, [2018, 2025], [2022, 2023])
    short = choice_reason("naive", False, [2021, 2025], [])
    assert "historique trop court" in short and "5 années utilisables (2021-2025)" in short
    assert "aucun modèle ne bat" not in short
    assert "aucun modèle ne bat" in choice_reason("naive", False, [2016, 2025], [2020, 2021])


def test_small_start_counts_are_not_declines():
    from sciforecast.trends.keywords import MIN_DECLINE_COUNT, PeriodGroups, GroupCount, compute_trends, declining

    p1 = PeriodGroups(start=2018, end=2020, total=21,
                      groups=[GroupCount(key="tiny", label="tiny", count=3)], truncated=False)
    p2 = PeriodGroups(start=2025, end=2025, total=316,
                      groups=[GroupCount(key="other", label="other", count=200)], truncated=False)
    ts = compute_trends([p1, p2], 0, 1)
    assert declining(ts) == [] and MIN_DECLINE_COUNT == 10
    assert [t.key for t in declining(ts, min_count=1)] == ["tiny"]


def test_api_filters_stale_declines():
    from sciforecast.api.app import _choice_reason, _filter_declining

    kw = {"keywords": {"declining": [{"key": "a", "start_count": 3}, {"key": "b", "start_count": 40}]}}
    assert [t["key"] for t in _filter_declining(kw)["keywords"]["declining"]] == ["b"]
    old = {"chosen_model": "naive", "chosen_reason": "aucun modèle ne bat la baseline", "cutoffs": [],
           "model_years": [2021, 2025]}
    assert "historique trop court" in _choice_reason(old)
    assert _choice_reason({"chosen_reason": "r"}) == "r"
