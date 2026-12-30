from datetime import datetime, timezone

import pytest

from sciforecast.synthesis.claims import ClaimRecord
from sciforecast.synthesis.fusion import Sentence, Synthesis, Theme, ThemeSynthesis, _by_id
from sciforecast.synthesis.quality import finalize, unsupported
from sciforecast.trends.models import Backtest
from sciforecast.trends.strict import choose, from_points, interval, project


def claim(i, quote):
    return ClaimRecord(claim_id=f"W{i}#01", paper_id=f"W{i}", title=f"Study {i}", year=2025,
                       field="results", kind="result", statement=quote, quotes=[quote], chunk_ids=["c"])


def test_only_grounded_content_can_define_a_theme():
    a = claim(1, "To the best of our knowledge this is the first review.")
    b = claim(2, "We compared two methods with 90% accuracy.")
    assert unsupported("Accuracy is 91%", [b.claim_id], {b.claim_id: b})
    assert unsupported("W8 reports 90%", [b.claim_id], {b.claim_id: b})
    assert not unsupported("W2 reports 90 %", [b.claim_id], {b.claim_id: b})
    assert _by_id([{"id": 1, "verdict": "unsupported"}, {"id": 1, "verdict": "supported"}]) == {1: {}}
    first = Sentence(text="This is the first review.", claim_ids=[a.claim_id], check="supported")
    second = Sentence(text="Accuracy is 90%.", claim_ids=[b.claim_id], check="supported")
    theme = ThemeSynthesis(theme=Theme(theme_id="T1", label="Always better", definition="Other topics"),
                           n_papers=10, evidence={}, summary=[first, second],
                           gaps=[Sentence(text="Data unavailable", claim_ids=[b.claim_id], check="supported")],
                           shared_points=[Sentence(text="Common finding", claim_ids=[a.claim_id]*2, check="supported")])
    s = Synthesis(session_id="S", fiches_version="v", themes=[theme], unassigned_claim_ids=[],
                  description_claim_ids=[], duplicate_claim_ids={}, papers_total=2, papers_in_themes=10,
                  writer_model="w", validator_model="c", generated_at=datetime.now(timezone.utc))
    finalize(s, [a, b])
    assert not theme.gaps and not theme.shared_points and len(theme.rejected) == 2
    assert theme.n_papers == 2 and theme.evidence == {"result": 2}
    assert theme.theme.label != "Always better" and "Other topics" not in theme.theme.definition
    assert a.quotes[0] in theme.summary[0].text and theme.summary[1].sources == {b.claim_id: b.quotes}


def test_one_lucky_win_is_not_enough_and_missing_dates_are_not_comparable():
    def rows(model, errors):
        return [Backtest(model=model, cutoff=i, horizon=2, target_year=i+2,
                         observed=.1, forecast=.1 + err) for i, err in enumerate(errors)]
    base = rows("naive", [.1]*4)
    for errors, expected in [([0, .11, .11, .11], "naive"), ([0]*3, "naive"),
                             ([.095]*4, "naive"), ([.01]*4, "drift")]:
        assert choose(base + rows("drift", errors), ["naive", "drift"])[0] == expected


def test_forecast_preserves_horizon_and_excludes_partial_data():
    points = [dict(year=year, complete=year < 2026, share=.1, counts={"xai_in_ai": 30, "ai": 300})
              for year in range(2015, 2027)]
    points[-1]["counts"]["xai_in_ai"] = 299
    report = from_points(points, 2)
    target = report["forecast"][-1]
    assert target["year"] == 2027 and target["value"] == .1
    assert target["error_count"] == 5 and target["low"] is None
    assert interval(.98, [.1]*8) == pytest.approx((.88, 1))
    points[-3]["counts"]["ai"] = 0
    assert not from_points(points, 2)["forecast"]
    with pytest.raises(ValueError):
        project((2021, 2023), (.1, .2), 2)


def test_future_target_cannot_change_previous_forecast():
    years = tuple(range(2008, 2026))
    values = tuple(.01 * (i+1) for i in range(len(years)))
    for h in (1, 2):
        result = project(years, values, h)
        expected = project(years[:-h], values[:-h], h)["forecast"][-1]
        # La dernière erreur de la procédure correspond au calcul sur la série tronquée.
        stats = next(m for m in result["evaluation"] if m["method"] == "procedure" and m["horizon"] == h)
        prev = next(m for m in project(years[:-1], values[:-1], h)["evaluation"]
                    if m["method"] == "procedure" and m["horizon"] == h)
        assert stats["bias"]*stats["n"] - prev["bias"]*prev["n"] == pytest.approx(expected["value"] - values[-1])
