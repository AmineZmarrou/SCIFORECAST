"""Règles de prévision ajoutées après vérification sur des sessions réelles (2026-12-29)."""

import json
from datetime import date

import numpy as np
import pytest

from sciforecast import cli
from sciforecast.config import Settings
from sciforecast.trends.keywords import PERIODS, periods_for
from sciforecast.trends.models import (
    BASELINE, MIN_TESTS, RECENT_CUTOFFS, ModelScore, backtest, choice_reason, forecast, select_model,
)
from sciforecast.trends.series import build_series

YEARS = list(range(2010, 2022))


def test_a_share_stays_between_0_and_1():
    falling = [0.5 - 0.1 * i for i in range(5)] + [0.08]  # dérive négative
    f = forecast(list(range(2018, 2024)), falling, "drift", 2, [], upper=1.0)
    assert [x.value for x in f] == [pytest.approx(0.0), pytest.approx(0.0)]
    rising = [0.2, 0.35, 0.5, 0.65, 0.8, 0.95]
    assert all(x.value <= 1.0 for x in forecast(list(range(2018, 2024)), rising, "drift", 2, [], upper=1.0))
    # sans part (comptes), pas de borne haute
    assert forecast(list(range(2018, 2024)), [1.0, 2, 3, 4, 5, 6], "drift", 1, [])[0].value == pytest.approx(7.0)


def test_interval_contains_the_forecast_and_flags_a_systematic_bias():
    accelerating = [float(1.1 ** (i * i / 4)) for i in range(12)]  # chaque prévision passée sous-estime
    f = forecast(YEARS, accelerating, "naive", 2, interval_cutoffs=list(range(2014, 2020)))
    for x in f:
        assert x.low is not None and x.low <= x.value <= x.high
        assert x.bias == "under"


def test_interval_needs_three_past_errors():
    values = [float(1.2 ** i) for i in range(12)]
    two = forecast(YEARS, values, "drift", 1, interval_cutoffs=[2018, 2019])  # 2 erreurs à 1 an
    assert two[0].low is None and two[0].bias is None
    assert forecast(YEARS, values, "drift", 1, [2018, 2019], min_errors=2)[0].low is not None  # protocole J5


def test_a_model_needs_enough_tests_to_replace_the_baseline():
    weak = [ModelScore(model="holt_damped", n=1, mae=0.1, mape=0.1, beats_baseline=True),
            ModelScore(model="naive", n=1, mae=0.3, mape=0.3, beats_baseline=False)]
    chosen, best, candidate = select_model(weak)
    assert (chosen, best, candidate.model) == (BASELINE, None, "holt_damped")
    reason = choice_reason(chosen, False, [2020, 2025], [2024], candidate)
    assert f"au moins {MIN_TESTS}" in reason and "1 prévision(s)" in reason
    strong = [weak[0].model_copy(update={"n": 5}), weak[1]]
    assert select_model(strong)[0] == "holt_damped"


def test_log_models_are_skipped_when_a_share_is_zero():
    values = [0.0, 0.01, 0.02, 0.03, 0.04, 0.05, 0.06]
    models = {r.model for r in backtest(list(range(2015, 2022)), values, [2020], 1, upper=1.0)}
    # holt_damped lit toute la série (le zéro de 2015) ; log_linear ne lit que les 5 dernières années
    assert models == {"naive", "drift", "log_linear"}


def test_keyword_periods_follow_the_last_complete_year():
    assert periods_for(2025) == PERIODS == [(2018, 2020), (2021, 2022), (2023, 2024), (2025, 2025)]
    assert periods_for(2026) == [(2019, 2021), (2022, 2023), (2024, 2025), (2026, 2026)]


def test_model_choice_uses_the_most_recent_cutoffs(tmp_path, monkeypatch):
    years = list(range(2008, 2026))
    # forte croissance jusqu'en 2019, puis plateau : sur les années récentes, la dernière valeur est la meilleure
    counts = [int(40 * 1.35 ** min(i, 11)) for i in range(len(years))]
    raw = {"xai": dict(zip(years, counts)), "xai_in_ai": dict(zip(years, counts)),
           "ai": {y: 20000 for y in years}, "all": {y: 10 ** 6 for y in years}}
    series = build_series(raw, years[0], years[-1], today=date(2026, 12, 29))
    monkeypatch.setattr("sciforecast.trends.series.collect_series", lambda *a, **k: series)
    args = cli._parser().parse_args(["trends", "--year-start", "2008", "--year-end", "2025", "--out-dir", str(tmp_path)])
    assert cli._trends(args, Settings(sciforecast_data_dir=tmp_path, _env_file=None)) == 0
    t = json.loads((tmp_path / "trends.json").read_text(encoding="utf-8"))
    assert t["cutoffs"] == list(range(2025 - RECENT_CUTOFFS, 2025))
    assert t["chosen_model"] == BASELINE and np.isclose(t["forecast"][0]["value"], counts[-1] / 20000)


def test_query_keywords_excluded_in_singular_and_plural():
    from sciforecast.trends.keywords import GroupCount, PeriodGroups, compute_trends

    groups = [GroupCount(key="deep-neural-network", label="deep neural network", count=40),
              GroupCount(key="image-classification", label="image classification", count=20)]
    p = PeriodGroups(start=2018, end=2020, total=400, groups=groups, truncated=False)
    keys = {t.key for t in compute_trends([p, p], 0, 1, exclude={"deep-learning", "deep-neural-networks"})}
    assert keys == {"image-classification"}
