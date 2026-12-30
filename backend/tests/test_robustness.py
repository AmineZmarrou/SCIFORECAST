"""Cas limites trouvés en vérifiant le projet sur des sessions réelles."""

import json
from datetime import date

import pytest

from sciforecast import cli
from sciforecast.config import Settings
from sciforecast.runner import capture_stderr
from sciforecast.trends.models import MIN_HISTORY, choice_reason
from sciforecast.trends.series import build_series


def test_failing_step_is_reported_not_raised():
    """Une exception devient un échec lisible : le service répond 200 avec code 1, le disjoncteur reste fermé."""
    def boom() -> int:
        raise ValueError("série trop courte")

    code, stderr = capture_stderr(boom)
    assert code == 1 and "ValueError : série trop courte" in stderr


@pytest.mark.parametrize(("years", "expected"), [
    ([2024, 2025], None),             # sujet trop récent : aucune prévision
    (list(range(2019, 2026)), "naive"),  # 7 années : prévision
])
def test_trends_with_short_history(tmp_path, monkeypatch, years, expected):
    raw = {k: {y: n for y in years} for k, n in (("xai", 30), ("xai_in_ai", 25), ("ai", 1000), ("all", 10**6))}
    series = build_series(raw, years[0], years[-1], today=date(2026, 12, 29))
    monkeypatch.setattr("sciforecast.trends.series.collect_series", lambda *a, **k: series)
    args = cli._parser().parse_args(["trends", "--year-start", str(years[0]), "--year-end", str(years[-1]),
                                     "--out-dir", str(tmp_path)])
    assert cli._trends(args, Settings(sciforecast_data_dir=tmp_path, _env_file=None)) == 0
    t = json.loads((tmp_path / "trends.json").read_text(encoding="utf-8"))
    assert t["chosen_model"] == expected
    if expected is None:
        assert t["forecast"] == [] and t["baseline_forecast"] == [] and t["scores"] == []
        assert f"au moins {MIN_HISTORY}" in t["chosen_reason"] and "Aucune prévision" in t["chosen_reason"]
    else:
        assert len(t["forecast"]) == args.horizon


def test_reason_without_forecast():
    assert "2 année(s) utilisable(s) (2024-2025)" in choice_reason(None, False, [2024, 2025], [])
    assert "aucune année utilisable" in choice_reason(None, False, None, [])


def test_api_and_pdf_accept_a_session_without_forecast(tmp_path):
    from fastapi.testclient import TestClient

    from conftest import authenticated_app as create_app
    from sciforecast.report.pdf import build_pdf

    sid = "20261229T000000Z-abcdef"
    corpus = tmp_path / "corpus" / sid
    corpus.mkdir(parents=True)
    filters = {"query": '"graph neural network"', "keywords": ["toxicity"], "year_start": 2024, "year_end": 2025}
    (corpus / "session.json").write_text(json.dumps({
        "id": sid, "status": "completed", "started_at": "2026-12-29T00:00:00Z", "rules_version": 2,
        "source": "openalex", "filters": filters, "stats": {"retained": 0}}), encoding="utf-8")
    (corpus / "papers.json").write_text("[]", encoding="utf-8")
    trends = tmp_path / "trends" / sid
    trends.mkdir(parents=True)
    expression = '("graph neural network") AND ("toxicity")'
    raw = {k: {2024: 30, 2025: 40} for k in ("xai", "xai_in_ai", "ai", "all")}
    series = build_series(raw, 2024, 2025, today=date(2026, 12, 29)).model_dump(mode="json")
    series["query"] = expression
    (trends / "trends.json").write_text(json.dumps({
        "series": series, "model_years": [2024, 2025], "cutoffs": [], "horizon": 2, "backtests": [], "scores": [],
        "chosen_model": None, "chosen_reason": choice_reason(None, False, [2024, 2025], []),
        "forecast": [], "baseline_forecast": []}), encoding="utf-8")
    (trends / "profile.json").write_text(json.dumps({
        "slug": "s", "query": expression, "domain_en": "gnn", "domain_fr": "gnn", "reference_subfield": "1702",
        "reference_label": "Artificial Intelligence"}), encoding="utf-8")
    f = TestClient(create_app(Settings(sciforecast_data_dir=tmp_path, _env_file=None))).get(
        f"/sessions/{sid}/forecasts").json()
    assert f["forecast"] == [] and f["chosen_model"] is None and "Aucune prévision" in f["chosen_reason"]
    assert f["same_query"] is True
    assert build_pdf(tmp_path, sid, "fiche-v4")[:5] == b"%PDF-"
