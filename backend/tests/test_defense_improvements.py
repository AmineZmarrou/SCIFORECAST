"""Tests de régression pour les améliorations pré-soutenance (tendances, synthèse, fiches, PDF)."""

from datetime import date, datetime, timezone
import json

import httpx

from sciforecast.analysis.fiche import Claim, _split_ellipsis_quotes, generate_fiche, rewording_issue
from sciforecast.documents.models import Chunk
from sciforecast.llm.client import LLMClient
from sciforecast.models import AccessStatus, Paper
from sciforecast.report.pdf import build_html, load_inputs
from sciforecast.synthesis.claims import ClaimRecord
from sciforecast.synthesis.fusion import Relation, Sentence, Synthesis, Theme, ThemeSynthesis
from sciforecast.synthesis.quality import _clean_prose_ids, finalize
from sciforecast.trends.presentation import published_trends
from sciforecast.trends.series import build_series
from sciforecast.trends.strict import project


def test_denominator_break_and_share_all_computed():
    raw = {
        "xai": {2023: 100, 2024: 120, 2025: 130},
        "xai_in_ai": {2023: 50, 2024: 60, 2025: 61},
        "ai": {2023: 1000, 2024: 1300, 2025: 1800},   # +30 % et +38 % : rupture dénominateur
        "all": {2023: 10000, 2024: 10500, 2025: 11000},  # +5 % : pas de rupture globale
    }
    s = build_series(raw, 2023, 2025, today=date(2026, 12, 29))
    assert [p.coverage_break for p in s.points] == [False, False, False]
    assert [p.denominator_break for p in s.points] == [False, True, True]
    assert s.points[1].share_all == 120 / 10500
    assert any("dénominateur de référence" in n for n in s.notes)


def test_published_trends_backfills_denominator_break_for_legacy_json():
    raw = {
        "policy": "strict-v1",
        "horizon": 2,
        "series": {
            "points": [
                {"year": 2024, "complete": True, "share": 0.05, "coverage_break": False,
                 "counts": {"xai": 100, "xai_in_ai": 50, "ai": 1000, "all": 10000}},
                {"year": 2025, "complete": True, "share": 0.04, "coverage_break": False,
                 "counts": {"xai": 120, "xai_in_ai": 56, "ai": 1400, "all": 10800}},
                {"year": 2026, "complete": False, "share": 0.02, "coverage_break": False,
                 "counts": {"xai": 130, "xai_in_ai": 56, "ai": 2800, "all": 13000}},
            ],
            "notes": [],
        },
        "forecast": [{"year": 2027, "value": 0.04, "low": None, "high": None}],
        "baseline_forecast": [{"year": 2027, "value": 0.04, "low": None, "high": None}],
    }
    res = published_trends(raw, today=date(2026, 12, 29))
    pts = res["series"]["points"]
    assert pts[1]["denominator_break"] is True
    assert pts[2]["denominator_break"] is False  # année partielle ignorée
    assert pts[1]["share_all"] == 120 / 10800
    assert any("dénominateur de référence +40%" in n for n in res["series"]["notes"])
    assert any("base fragile" in n for n in res["series"]["notes"])


def test_strict_project_preserves_by_horizon_metadata():
    years = tuple(range(2015, 2026))
    shares = tuple(0.01 + 0.005 * i for i in range(len(years)))
    res = project(years, shares, 2)
    assert set(res["by_horizon"]) == {"1", "2"}
    assert res["by_horizon"]["1"]["horizon"] == 1
    assert res["by_horizon"]["2"]["horizon"] == 2
    assert res["chosen_model"] == res["by_horizon"]["2"]["chosen_model"]


def test_synthesis_finalize_keeps_safe_label_and_cleans_prose_ids():
    a = ClaimRecord(
        claim_id="W4391212648#01", paper_id="W4391212648",
        title="Deep Learning for PPG Signals: A Comprehensive Review", year=2025,
        field="results", kind="result",
        statement="Deep learning methods achieve improved flexibility for PPG signals.",
        quotes=["deep learning methods achieve improved flexibility for PPG signals"],
        chunk_ids=["W4391212648:c0001"],
    )
    b = ClaimRecord(
        claim_id="W4411111215#02", paper_id="W4411111215",
        title="Machine Learning for ADMET Prediction", year=2024,
        field="results", kind="result",
        statement="Machine learning models outperform traditional methods on ADMET endpoints.",
        quotes=["machine learning models outperform traditional methods on ADMET endpoints"],
        chunk_ids=["W4411111215:c0001"],
    )
    t = ThemeSynthesis(
        theme=Theme(theme_id="T1", label="Deep learning and machine learning performance", definition="Old def"),
        n_papers=2, evidence={"result": 2},
        summary=[Sentence(text="W4391212648#01 reports improved flexibility [W4391212648#01].",
                          claim_ids=[a.claim_id], check="supported"),
                 Sentence(text="W4411111215#02 reports gains on ADMET endpoints.",
                          claim_ids=[b.claim_id], check="supported")],
        relations=[Relation(kind="nuance", topic="Domains", side_a=[a.claim_id], side_b=[b.claim_id],
                            explanation="W4391212648#01 targets PPG while W4411111215#02 targets ADMET.",
                            conditions="different domains", validation="nuance", explanation_check="supported")],
    )
    s = Synthesis(session_id="S", fiches_version="fiche-v4", themes=[t],
                  unassigned_claim_ids=[], description_claim_ids=[], duplicate_claim_ids={},
                  papers_total=2, papers_in_themes=2, writer_model="w", validator_model="c",
                  generated_at=datetime.now(timezone.utc))
    finalize(s, [a, b])
    assert t.theme.label == "Deep learning and machine learning performance"
    assert "W4391212648" not in t.summary[0].text
    assert "W4411111215" not in t.summary[1].text
    assert "Deep Learning for PPG Signals" in t.summary[0].text
    assert "W4391212648" not in t.relations[0].explanation
    assert "W4411111215" not in t.relations[0].explanation
    assert "W999999#01" in _clean_prose_ids("Unknown W999999#01 stays.", {a.claim_id: a})


def test_ellipsis_auto_split_recovers_valid_contiguous_quotes():
    c = Chunk(
        chunk_id="W1:c0001", paper_id="W1", section="abstract", content_level="abstract",
        text="We follow PRISMA guidelines for screening. In total 281 records were preselected. Finally 72 retained studies are analyzed.",
    )
    raw = {"method": {
        "statement": "The review follows PRISMA guidelines, preselects 281 records, and analyzes 72 retained studies.",
        "kind": "description",
        "chunk_ids": ["W1:c0001"],
        "quotes": ["We follow PRISMA guidelines for screening ... Finally 72 retained studies are analyzed"],
    }}
    fixed = _split_ellipsis_quotes(raw, {"W1:c0001": c})
    assert fixed["method"]["quotes"] == [
        "We follow PRISMA guidelines for screening",
        "Finally 72 retained studies are analyzed",
    ]
    # Via generate_fiche : la fiche conserve bien l'affirmation sans perdre le contrôle verbatim
    paper = Paper(openalex_id="W1", title="Review", publication_year=2026,
                  access_status=AccessStatus.ABSTRACT_ONLY, rank=1,
                  retrieved_at=datetime(2026, 1, 1, tzinfo=timezone.utc))
    llm = LLMClient("https://x/v1", "m", "K",
                    transport=httpx.MockTransport(lambda r: httpx.Response(
                        200, json={"model": "m", "usage": {}, "choices": [{"message": {"content": json.dumps(raw)}}]})),
                    sleep=lambda s: None, max_retries=0)
    fiche = generate_fiche(paper, [c], "abstract", llm)
    assert fiche.content.method is not None and len(fiche.content.method.quotes) == 2


def test_several_with_exact_fraction_is_not_rejected():
    c = Claim(
        statement="Four of the 30 studies (13%) reported high predictive accuracy.",
        kind="result", chunk_ids=["W1:c0001"],
        quotes=["several studies (4/30, 13%) reporting high predictive accuracy"],
    )
    assert rewording_issue(c) is None


def test_pdf_strict_v1_uses_eligible_and_evaluation_bias(tmp_path):
    sid = "20261229T213704Z-3b3b18"
    c = tmp_path / "corpus" / sid
    c.mkdir(parents=True)
    (c / "session.json").write_text(json.dumps({
        "id": sid, "source": "openalex", "request_filter": "f", "started_at": "2026-12-29T21:37:04Z",
        "status": "completed", "errors": [],
        "filters": {"query": '"ml" AND "dl"', "year_start": 2026, "year_end": 2026, "types": ["article"],
                    "languages": ["en"], "max_results": 10},
        "stats": {"source_total_count": 10, "raw_records": 10, "retained": 10, "duplicates": 0, "excluded": 0,
                  "by_access_status": {"abstract_only": 10}},
    }), encoding="utf-8")
    (c / "papers.json").write_text("[]", encoding="utf-8")
    tr = tmp_path / "trends" / sid
    tr.mkdir(parents=True)
    (tr / "trends.json").write_text(json.dumps({
        "policy": "strict-v1", "horizon": 2, "chosen_model": "naive", "chosen_reason": "aucun éligible",
        "series": {"query": '"ml" AND "dl"', "notes": [], "points": [
            {"year": 2024, "complete": True, "share": 0.03, "coverage_break": False,
             "counts": {"xai": 100, "xai_in_ai": 30, "ai": 1000, "all": 10000}},
            {"year": 2025, "complete": True, "share": 0.03, "coverage_break": False,
             "counts": {"xai": 120, "xai_in_ai": 42, "ai": 1400, "all": 10800}},
        ]},
        "scores": [
            {"model": "drift", "mae": 0.004, "n": 4, "wins": 2, "beats_baseline": True, "eligible": False},
            {"model": "naive", "mae": 0.005, "n": 4, "wins": 0, "beats_baseline": False, "eligible": False},
        ],
        "evaluation": [{"method": "procedure", "horizon": 2, "n": 5, "mae": 0.005, "bias": -0.005,
                        "with_interval": 0, "in_interval": 0}],
        "forecast": [{"model": "naive", "year": 2027, "value": 0.03, "low": None, "high": None, "bias": None}],
        "baseline_forecast": [{"model": "naive", "year": 2027, "value": 0.03, "low": None, "high": None, "bias": None}],
    }), encoding="utf-8")
    (tr / "keywords.json").write_text(json.dumps({
        "keywords": {"periods": [{"start": 2018, "end": 2020}, {"start": 2025, "end": 2025}],
                     "emerging": [], "declining": [{"label": "cnn", "decline": 0.4}]}
    }), encoding="utf-8")
    html = build_html(load_inputs(tmp_path, sid, "fiche-v4"))
    assert "Retenu (critère strict)" in html
    assert "<td>drift</td><td>0.4000</td><td>2 / 4</td><td>non</td>" in html
    assert "Biais moyen de la procédure" in html and "-0.50 pt" in html
    assert "dénominateur +40%" in html
    assert "En recul (part relative)" in html
