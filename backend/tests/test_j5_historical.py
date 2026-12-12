"""J5 : rejeu de la procédure de prévision aux coupures historiques (pas de fuite, garde-fou, baseline)."""

import pytest

from sciforecast.trends.historical import internal_cutoffs, replay, summarize

YEARS = list(range(2018, 2026))
GROWTH = [0.001 * 1.5 ** i for i in range(len(YEARS))]  # croissance régulière : un modèle de tendance gagne


def test_guard_blocks_short_history():
    choice, preds = replay(YEARS, GROWTH, 2021, 2)
    assert not choice.predictable and preds == [] and "minimum 5" in choice.reason
    choice, preds = replay(YEARS, GROWTH, 2021, 2, min_history=3)  # essai exploratoire
    assert choice.predictable and {p.target_year for p in preds} == {2022, 2023}


def test_no_future_data_is_used():
    poisoned = GROWTH[:5] + [999.0, 999.0, 999.0]  # années > 2022 : ne doivent pas influencer la coupure 2022
    c1, p1 = replay(YEARS, GROWTH, 2022, 2)
    c2, p2 = replay(YEARS, poisoned, 2022, 2)
    assert c1.chosen_model == c2.chosen_model and c1.internal_cutoffs == c2.internal_cutoffs
    assert [p.forecast for p in p1] == [p.forecast for p in p2]


def test_internal_cutoffs_stay_inside_history():
    assert internal_cutoffs([2018, 2019, 2020, 2021, 2022, 2023], 5) == [2022]
    assert internal_cutoffs([2018, 2019, 2020, 2021, 2022], 5) == []


def test_procedure_keeps_baseline_without_internal_test():
    choice, preds = replay(YEARS, GROWTH, 2022, 2)   # 5 années : aucune coupure interne possible
    assert choice.chosen_model == "naive" and "aucun test interne" in choice.reason
    proc = [p for p in preds if p.method == "procedure"]
    base = [p for p in preds if p.method == "baseline"]
    assert [p.forecast for p in proc] == [p.forecast for p in base]


def test_procedure_picks_a_trend_model_when_it_wins_internally():
    choice, preds = replay(YEARS, GROWTH, 2024, 1)
    assert choice.chosen_model != "naive" and choice.internal_cutoffs == [2022, 2023]
    scores = {s.method: s for s in summarize(preds)}
    assert scores["procedure"].mape < scores["baseline"].mape
    assert scores["procedure"].n == 1 and scores["procedure"].mape == pytest.approx(
        [p for p in preds if p.method == "procedure"][0].rel_error)
