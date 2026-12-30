from datetime import date
from unittest.mock import MagicMock

import pytest

from sciforecast.api.pg_jobs import PgJobRunner
from sciforecast.synthesis.claims import ClaimRecord
from sciforecast.synthesis.fusion import source_overview
from sciforecast.trends.historical import evaluate_current, replay
from sciforecast.trends.presentation import published_trends


def test_current_year_is_observed_only_and_next_horizon_is_preserved():
    points = [{"year": 2025, "complete": True, "coverage_break": True},
              {"year": 2026, "complete": False, "share": 3425/203831, "coverage_break": True}]
    forecasts = [{"year": 2026, "low": .0312}, {"year": 2027, "low": .0310}]
    raw = {"series": {"points": points, "notes": ["2026 : total OpenAlex +25%", "2026 incomplète"]},
           "forecast": forecasts, "baseline_forecast": forecasts}
    result = published_trends(raw, date(2026, 12, 29))
    assert result["forecast"] == result["baseline_forecast"] == [forecasts[1]]
    assert result["series"]["points"][1]["share"] == 3425/203831
    assert [p["coverage_break"] for p in result["series"]["points"]] == [True, False]
    assert result["series"]["notes"] == ["2026 incomplète"]
    assert published_trends(raw, date(2027, 1, 1))["forecast"] == []
    assert len(raw["forecast"]) == 2


def test_overview_uses_actual_quotes_and_requires_two_sources():
    def claim(i, quote):
        return ClaimRecord(claim_id=f"W{i}#01", paper_id=f"W{i}", title=f"Study {i}", year=2024,
                           field="results", kind="result", statement="Unrelated interpretation",
                           quotes=[quote], chunk_ids=["C1"])
    a, b = claim(1, "First finding"), claim(2, "Second finding")
    with pytest.raises(ValueError):
        source_overview([a, a, claim(3, " ")])
    overview = source_overview([a, b])
    assert not overview.shared_points and not overview.relations
    assert overview.n_papers == 2
    for sentence, original in zip(overview.contributions, [a, b], strict=True):
        assert original.quotes[0] in sentence.text and original.statement not in sentence.text
        assert sentence.claim_ids == [original.claim_id] and sentence.check is None


def test_replay_does_not_use_future_or_promote_from_one_test():
    years = list(range(2018, 2026))
    values = [i / 10 for i in range(1, 9)]
    choice, rows = replay(years, values, 2023, 2, current=True)
    assert choice.chosen_model == "naive"
    assert rows and all(p.forecast == .6 and p.low is None for p in rows)
    metrics = evaluate_current(years, values[:-1] + [0.0], 2)
    assert {(m["method"], m["horizon"]) for m in metrics} == {
        (method, h) for method in ("baseline", "procedure") for h in (1, 2)}
    assert all(0 <= m["mae"] <= 1 and m["n"] > 0 for m in metrics)


def test_release_on_insert_error():
    runner = object.__new__(PgJobRunner)
    runner.engine, runner.lock_key, runner.t = MagicMock(), 123, MagicMock()
    conn = runner.engine.connect.return_value
    runner.engine.begin.return_value.__enter__.return_value.execute.side_effect = RuntimeError("insert")
    with pytest.raises(RuntimeError, match="insert"):
        runner.submit("pipeline", "session", lambda _: None)
    assert "pg_advisory_unlock" in str(conn.execute.call_args.args[0])
    conn.close.assert_called_once()
