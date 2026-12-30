"""J6 : rapport final PDF (échappement, parties absentes annoncées, statuts de validation, route protégée)."""

import json
from datetime import datetime, timezone

import pymupdf
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from conftest import authenticated_app as create_app
from sciforecast.cli import main
from sciforecast.config import Settings
from sciforecast.report.pdf import QUOTE_MAX, build_html, build_pdf, html_to_pdf, load_inputs

SID = "20261207T192859Z-f44a6e"
EVIL = "<script>alert(1)</script>"


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")


@pytest.fixture
def data(tmp_path):
    c = tmp_path / "corpus" / SID
    write(c / "session.json", {
        "id": SID, "source": "openalex", "request_filter": "f", "request_params": {"include_pulled": "true"},
        "started_at": "2026-12-07T19:28:59Z", "status": "completed", "errors": [],
        "filters": {"query": '"explainable AI"', "year_start": 2017, "year_end": 2025, "types": ["article"],
                    "languages": ["en"], "access": "all", "min_citations": None, "max_results": 2},
        "stats": {"source_total_count": 10, "raw_records": 2, "retained": 2, "duplicates": 0, "excluded": 0,
                  "by_access_status": {"full_text": 1, "abstract_only": 1}}})
    write(c / "papers.json", [
        {"openalex_id": "W1", "rank": 1, "title": f"Titre {EVIL}", "authors": ["Ana Été"], "publication_year": 2021,
         "doi": "10.1/x", "access_status": "full_text", "is_retracted": True},
        {"openalex_id": "W2", "rank": 2, "title": "Second", "authors": [], "publication_year": 2020,
         "access_status": "abstract_only"}])
    write(tmp_path / "fiches" / SID / "fiche-v5" / "W1.json", {
        "paper_id": "W1", "title": f"Titre {EVIL}", "year": 2021, "authors": ["Ana Été"], "content_level": "full_text",
        "content": {"results": [{"statement": f"Effet mesuré {EVIL}", "kind": "result", "chunk_ids": ["W1:c0001"],
                                 "quotes": ["x" * (QUOTE_MAX + 50)]}]}})
    return tmp_path


def text_of(pdf: bytes) -> str:
    doc = pymupdf.open(stream=pdf, filetype="pdf")
    return "".join(p.get_text() for p in doc)


def test_untrusted_text_is_escaped(data):
    html = build_html(load_inputs(data, SID, "fiche-v5"))
    assert "<script>" not in html and "&lt;script&gt;" in html
    assert "x" * (QUOTE_MAX + 1) not in html  # citations tronquées (NF02)


def test_missing_parts_and_statuses_are_announced(data):
    html = build_html(load_inputs(data, SID, "fiche-v5"), datetime(2026, 12, 9, tzinfo=timezone.utc))
    assert "La synthèse n'a pas encore été produite" in html
    assert "Les tendances n'ont pas encore été calculées" in html
    assert "Version fiche-v5 : validée" in html
    assert "[rétracté]" in html and "2026-12-09 00:00 UTC" in html
    html_unaudited = build_html(load_inputs(data, SID, "fiche-v9"))
    assert "Aucune fiche n'a été produite" in html_unaudited


def test_scenarios_section(data):
    assert "Scénarios non produits" in build_html(load_inputs(data, SID, "fiche-v5"))
    write(data / "trends" / "trends.json", {"series": {"query": '"explainable AI"', "points": [], "notes": []},
                                            "scores": [], "forecast": [], "chosen_reason": "r"})
    write(data / "trends" / "scenarios.json", {
        "made_on": "2026-12-12", "base_year": 2025, "base_share": 0.0264, "check_dates": {"2026": "2027-07-01"},
        "scenarios": [{"label": "Haut <x>", "bands": {"2026": [0.0336, None]}, "models_in_band": ["drift"],
                       "hypotheses": ["h1"], "evidence": [{"ref": "W1#01", "note": "n"}], "indicators": ["i1"]}]})
    html = build_html(load_inputs(data, SID, "fiche-v5"))
    assert "Haut &lt;x&gt;" in html and "]3.36 % ; —]" in html and "part 2026 le 2027-07-01" in html
    assert "non relues par une personne" in html


def test_networks_section(data):
    assert "Réseaux de citations et de collaboration</b> : non calculés" in build_html(load_inputs(data, SID, "fiche-v5"))
    write(data / "trends" / SID / "networks.json", {
        "session_id": SID, "papers": 2, "papers_with_references": 2, "citation_edges": 1, "isolated_papers": 0,
        "most_cited_in_corpus": [{"id": "W2", "title": "Titre <x>", "year": 2020, "cited_by_corpus": 1}],
        "common_references": [], "authors": 3, "coauthor_edges": 2, "collaboration_components": 1,
        "largest_component_authors": 3, "top_authors": [], "countries": [{"country": "MA", "papers": 2}],
        "international_share": 0.5, "notes": []})
    html = build_html(load_inputs(data, SID, "fiche-v5"))
    assert "1 citations entre articles" in html and "Titre &lt;x&gt;" in html and "50 %" in html and "MA 2" in html


def test_verification_section(data):
    assert "Contrôle non lancé" in build_html(load_inputs(data, SID, "fiche-v5"))
    write(data / "verification" / SID / "verification.json", {
        "fiches_version": "fiche-v5", "retractions": [], "synthesis_unknown_ids": [],
        "references": {"counts": {"vérifiée": 1, "introuvable": 1}, "items": [
            {"openalex_id": "W2", "doi": "10.1/<b>", "status": "introuvable", "detail": "inconnu"}]},
        "support": {"counts": {"soutenue": 1}}})
    html = build_html(load_inputs(data, SID, "fiche-v5"))
    assert "vérifiée 1 ; introuvable 1" in html and "10.1/&lt;b&gt;" in html and "soutenue 1" in html


def test_unaudited_synthesis_is_flagged(data):
    write(data / "synthesis" / SID / "synthesis.json", {"version": "synthesis-v7", "themes": []})
    assert "Version synthesis-v7 : non auditée" in build_html(load_inputs(data, SID, "fiche-v5"))


def test_pdf_contains_expected_text(data):
    text = text_of(build_pdf(data, SID, "fiche-v5"))
    for needle in ("1. Paramètres et sources", "8. Bibliographie (2 articles)", "mesuré <script>alert(1)</script>",
                   "Ana Été", "include_pulled=true", "page 1 /"):
        assert needle in text, needle


def test_html_to_pdf_handles_many_pages():
    doc = pymupdf.open(stream=html_to_pdf("".join(f"<p>ligne {i}</p>" for i in range(400))), filetype="pdf")
    assert doc.page_count > 1 and f"page {doc.page_count} / {doc.page_count}" in doc[-1].get_text()


def test_invalid_or_unknown_session(data):
    with pytest.raises(ValueError):
        load_inputs(data, "../../etc", "fiche-v5")
    with pytest.raises(FileNotFoundError):
        load_inputs(data, "20200101T000000Z-aaaaaa", "fiche-v5")


def api(data, token=None):
    s = Settings(sciforecast_data_dir=data, SCIFORECAST_API_TOKEN=token, openalex_api_key=SecretStr("k"),
                 _env_file=None)
    return TestClient(create_app(s))


def test_pdf_route(data):
    r = api(data).get(f"/sessions/{SID}/report.pdf")
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf"
    assert r.content.startswith(b"%PDF") and f"rapport-{SID}.pdf" in r.headers["content-disposition"]
    assert api(data).get("/sessions/20200101T000000Z-aaaaaa/report.pdf").status_code == 404
    assert api(data).get("/sessions/bad-id/report.pdf").status_code == 422


def test_pdf_route_requires_token(data):
    c = api(data, token="t0ken")
    assert c.get(f"/sessions/{SID}/report.pdf").status_code == 401
    assert c.get(f"/sessions/{SID}/report.pdf", headers={"Authorization": "Bearer t0ken"}).status_code == 200


def test_cli_report(data, monkeypatch, tmp_path):
    monkeypatch.setenv("SCIFORECAST_DATA_DIR", str(data))
    out = tmp_path / "r.pdf"
    assert main(["report", "--session", SID, "--fiches", "fiche-v5", "--out", str(out)]) == 0
    assert out.read_bytes().startswith(b"%PDF")
    assert main(["report", "--session", "bad", "--out", str(out)]) == 2
