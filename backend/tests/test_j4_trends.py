"""J4 : séries normalisées (F13) et prévisions comparées à une baseline (F14)."""

from datetime import date

import httpx
import numpy as np
import pytest

from sciforecast.connectors.openalex import OpenAlexClient
from sciforecast.trends.models import (
    MIN_HISTORY, backtest, drift, forecast, holt_damped, log_linear, naive, score,
)
from sciforecast.trends.series import SERIES_FILTERS, build_series, collect_series

RAW = {
    "xai": {2019: 100, 2020: 200, 2021: 400, 2022: 800},
    "xai_in_ai": {2019: 50, 2020: 100, 2021: 200, 2022: 400},
    "ai": {2019: 1000, 2020: 1000, 2021: 2000, 2022: 2000},
    "all": {2019: 10000, 2020: 10500, 2021: 13000, 2022: 13200},
}


def test_share_is_normalised_by_ai_volume():
    s = build_series(RAW, 2019, 2022, today=date(2026, 12, 9))
    assert [p.share for p in s.points] == [0.05, 0.10, 0.10, 0.20]


def test_incomplete_year_excluded_and_flagged():
    s = build_series(RAW, 2019, 2022, today=date(2022, 6, 1))
    assert [p.complete for p in s.points] == [True, True, True, False]
    assert [p.year for p in s.complete_points()] == [2019, 2020, 2021]
    assert any("2022 incomplète" in n for n in s.notes)


def test_coverage_break_flagged():
    s = build_series(RAW, 2019, 2022, today=date(2026, 1, 1))
    breaks = [p.year for p in s.points if p.coverage_break]
    assert breaks == [2021]  # +24 % ; 2020 (+5 %) et 2022 (+1,5 %) ne le sont pas
    assert any("2021" in n and "rupture" in n for n in s.notes)


def test_collect_series_one_grouped_request_per_series():
    seen = []

    def handler(req):
        seen.append(req.url.params["filter"])
        assert req.url.params["group_by"] == "publication_year"
        return httpx.Response(200, json={"meta": {"cost_usd": 0.001}, "results": [],
                                         "group_by": [{"key": "2020", "count": 5}, {"key": "2021", "count": 7}]})

    with OpenAlexClient(transport=httpx.MockTransport(handler), sleep=lambda s: None) as c:
        s = collect_series(c, 2020, 2021, today=date(2026, 1, 1))
    assert len(seen) == len(SERIES_FILTERS) and all("publication_year:2020-2021" in f for f in seen)
    assert "primary_topic.subfield.id:1702" in seen[1] and s.cost_usd == pytest.approx(0.004)


@pytest.mark.parametrize(("today", "previous"), [
    (date(2026, 12, 29), "2025-12-29"),
    (date(2024, 2, 29), "2023-02-28"),
])
def test_current_year_compares_matching_dates_only(today, previous):
    seen = []

    def handler(req):
        query = req.url.params["filter"]
        seen.append(query)
        num = "title_and_abstract.search" in query
        if query.endswith(previous):
            groups = [{"key": str(today.year - 1), "count": 30 if num else 100}]
        else:
            groups = [{"key": str(today.year - 1), "count": 40 if num else 110},
                      {"key": str(today.year), "count": 32 if num else 200}]
        return httpx.Response(200, json={"group_by": groups})

    with OpenAlexClient(transport=httpx.MockTransport(handler), sleep=lambda s: None) as client:
        s = collect_series(client, today.year-1, today.year, today=today)
    assert all(q.endswith(f"to_publication_date:{today}") for q in seen[:4])
    assert len(seen) == 6 and all(q.endswith(f"to_publication_date:{previous}") for q in seen[4:])
    assert s.complete_points()[0].share == pytest.approx(40/110)
    p = s.points[-1]
    assert not p.complete and p.share == pytest.approx(32/200)
    assert p.comparison.previous_subject == 30 and p.comparison.previous_total == 100


# --- modèles ------------------------------------------------------------------------

def test_models_on_exact_exponential():
    y = np.array([1.0, 2.0, 4.0, 8.0, 16.0, 32.0])
    assert naive(y, 2).tolist() == [32.0, 32.0]
    assert drift(y, 1)[0] == pytest.approx(32 + 31 / 5)
    assert log_linear(y, 2) == pytest.approx([64.0, 128.0], rel=1e-6)
    assert holt_damped(y, 1)[0] == pytest.approx(64.0, rel=0.1)


def test_backtest_uses_only_data_before_cutoff():
    years = list(range(2010, 2021))
    values = [float(2 ** i) for i in range(11)]
    values[-1] = 1e9  # valeur aberrante après la coupure : ne doit pas influencer la prévision
    res = [r for r in backtest(years, values, [2016], horizon=2) if r.model == "log_linear"]
    assert [r.target_year for r in res] == [2017, 2018]
    assert res[0].forecast == pytest.approx(128.0, rel=1e-6)


def test_short_history_refused():
    with pytest.raises(ValueError, match="historique insuffisant"):
        forecast([2020, 2021, 2022], [1.0, 2.0, 3.0], "naive", 2, [])
    assert backtest(list(range(2018, 2023)), [1.0] * 5, [2020], 1) == []  # 3 ans avant la coupure < MIN_HISTORY
    assert MIN_HISTORY == 5


def test_score_flags_whether_model_beats_baseline():
    years = list(range(2010, 2022))
    trend = [float(1.3 ** i) for i in range(12)]
    s = {x.model: x for x in score(backtest(years, trend, [2016, 2017, 2018], horizon=2))}
    assert s["log_linear"].beats_baseline and not s["naive"].beats_baseline
    flat = [1.0] * 6 + [2.0] * 6  # palier : après le saut, la baseline est exacte, une tendance extrapole à tort
    s = {x.model: x for x in score(backtest(years, flat, [2017, 2018, 2019], horizon=2))}
    assert not s["log_linear"].beats_baseline and not s["drift"].beats_baseline


def test_forecast_interval_from_past_errors():
    years = list(range(2010, 2022))
    rng = np.random.default_rng(0)
    values = [float(1.2 ** i * (1 + 0.05 * rng.standard_normal())) for i in range(12)]
    f = forecast(years, values, "log_linear", 2, interval_cutoffs=list(range(2014, 2020)))
    assert [x.year for x in f] == [2022, 2023]
    assert all(x.low is not None and x.low < x.value < x.high for x in f)
