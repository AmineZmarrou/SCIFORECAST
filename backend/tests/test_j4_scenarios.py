"""J4 : scénarios (bandes disjointes et complètes, preuves existantes, pas de probabilité)."""

from datetime import date

import pytest

from sciforecast.config import PILOT_SESSION_ID, REFERENCE_FICHES_VERSION, REPO_ROOT
from sciforecast.trends.scenarios import SCENARIOS, check_evidence, check_wording, compute, which

YEARS = list(range(2018, 2026))
SHARES = [0.00127, 0.00239, 0.0048, 0.00793, 0.0109, 0.0138, 0.0178, 0.0264]


@pytest.fixture
def result():
    return compute(2025, 0.0264, YEARS, SHARES, made_on=date(2026, 12, 12))


def test_three_scenarios_with_hypotheses_evidence_indicators():
    assert len(SCENARIOS) >= 3
    for s in SCENARIOS:
        assert s.hypotheses and len(s.evidence) >= 2 and s.indicators


def test_bands_are_disjoint_and_cover_everything(result):
    for year in (2026, 2027):
        for share in (0.0, 0.01, 0.0264, 0.02641, 0.0336, 0.0337, 0.0426, 0.0427, 0.2):
            assert which(result, year, share) in {"haut", "central", "bas"}
    assert which(result, 2026, 0.0264) == "bas" and which(result, 2026, 0.0265) == "central"
    assert which(result, 2026, 0.0335) == "central" and which(result, 2026, 0.0336) == "haut"
    assert which(result, 2027, 0.0425) == "central" and which(result, 2027, 0.0428) == "haut"


def test_models_land_in_one_band_each(result):
    placed = [m for s in result["scenarios"] for m in s["models_in_band"]]
    assert sorted(placed) == sorted(result["model_forecasts"]) and len(placed) == len(set(placed))
    assert result["check_dates"][2027] == "2028-07-01" and result["made_on"] == "2026-12-12"


def test_indicator_thresholds_match_bands(result):
    import re

    for s in result["scenarios"]:
        bands = {f"{v * 100:.2f}".replace(".", ",") for lo, hi in s["bands"].values() for v in (lo, hi) if v is not None}
        written = {n for i in s["indicators"] for n in re.findall(r"(\d+,\d\d) %", i)}
        assert written and written == bands, (s["key"], written, bands)
        assert not any("{" in i for i in s["indicators"])
    assert "2,64 %" in result["scenarios"][2]["indicators"][0] and "2026" in result["scenarios"][2]["indicators"][0]


def test_no_probability_wording():
    assert check_wording() == []


def test_evidence_ids_exist_in_reference_fiches():
    fiches = REPO_ROOT / "data" / "fiches" / PILOT_SESSION_ID / REFERENCE_FICHES_VERSION
    if not fiches.is_dir():
        pytest.skip("fiches pilotes absentes (données hors Git)")
    from sciforecast.synthesis.claims import load_claims

    assert check_evidence({c.claim_id for c in load_claims(fiches)}) == []
    assert check_evidence(set()) != []
