"""J3 : fusion des connaissances (F10, F11, F12)."""

import json
from datetime import datetime, timezone

import httpx
import numpy as np

from sciforecast.synthesis.claims import ClaimRecord
from sciforecast.synthesis.cluster import average_linkage, cluster_claims, content_text, find_duplicates, normalize
from sciforecast.synthesis.fusion import (
    ANALYSE_PROMPT, Theme, build_synthesis, check_relation, check_sentence, render_markdown,
)
from sciforecast.llm.client import LLMClient


def rec(cid, statement, kind="result", year=2021):
    return ClaimRecord(claim_id=cid, paper_id=cid.split("#")[0], title="T", year=year, field="results", kind=kind,
                       statement=statement, quotes=["a verbatim quote here"], chunk_ids=["x"])


# --- regroupement et doublons ---------------------------------------------------

def test_content_text_strips_attribution_frames():
    assert content_text("The authors note that SHAP is unstable.") == "SHAP is unstable."
    assert content_text("Reference (128) notes that evaluation is open.") == "Evaluation is open."
    assert content_text("Longo (2016) mentions that data is lacking.") == "Data is lacking."
    assert content_text("SHAP is unstable.") == "SHAP is unstable."


def test_average_linkage_groups_close_vectors():
    v = normalize([[1, 0], [0.99, 0.1], [0, 1], [0.1, 0.99]])
    assert average_linkage(v, threshold=0.2) == [[0, 1], [2, 3]]
    assert average_linkage(v, threshold=2.0) == [[0, 1, 2, 3]]


def test_duplicates_only_within_same_paper():
    claims = [rec("W1#01", "a"), rec("W1#02", "a bis"), rec("W2#01", "a ter")]
    vecs = [[1, 0], [1, 0.01], [1, 0]]
    assert find_duplicates(claims, vecs) == {"W1#02": "W1#01"}


def test_cluster_keeps_descriptions_apart_and_requires_two_papers():
    claims = [rec("W1#01", "x"), rec("W2#01", "x"), rec("W3#01", "y"), rec("W4#01", "d", kind="description")]
    themes, isolated, desc = cluster_claims(claims, [[1, 0], [1, 0], [0, 1], [1, 0]], threshold=0.1)
    assert [[c.claim_id for c in t] for t in themes] == [["W1#01", "W2#01"]]
    assert [c.claim_id for c in isolated] == ["W3#01"] and [c.claim_id for c in desc] == ["W4#01"]


# --- contrôles déterministes (F10, F12) ----------------------------------------------

IDS = {"W1#01", "W2#01", "W3#01"}


def test_sentence_needs_sources_from_theme():
    assert check_sentence({"text": "X", "claim_ids": []}, IDS)[1] == "aucune source citée"
    assert "hors du thème" in check_sentence({"text": "X", "claim_ids": ["W9#01"]}, IDS)[1]
    s, why = check_sentence({"text": "Two papers report X.", "claim_ids": ["W1#01", "W2#01", "W1#01"]}, IDS)
    assert why is None and s.claim_ids == ["W1#01", "W2#01"] and s.n_papers == 2


def test_consensus_language_rejected():
    for text in ("There is a consensus that SHAP is unstable.", "Most studies agree that X.",
                 "It is well-established that X.", "The literature shows that X."):
        s, why = check_sentence({"text": text, "claim_ids": ["W1#01"]}, IDS)
        assert s is None and "F12" in why, text
    assert "consensus" in ANALYSE_PROMPT


def test_relation_checks():
    ok, why = check_relation({"kind": "contradiction", "topic": "t", "side_a": ["W1#01"], "side_b": ["W2#01"],
                              "explanation": "e", "conditions": "different domains"}, IDS)
    assert why is None and ok.conditions == "different domains"
    assert check_relation({"kind": "contradiction", "side_a": ["W1#01"], "side_b": []}, IDS)[1] == "un des deux côtés est vide"
    assert "partagent" in check_relation({"kind": "nuance", "side_a": ["W1#01"], "side_b": ["W1#01", "W2#01"]}, IDS)[1]
    assert "hors du thème" in check_relation({"kind": "nuance", "side_a": ["W1#01"], "side_b": ["W7#01"]}, IDS)[1]
    assert check_relation({"kind": "opposition", "side_a": ["W1#01"], "side_b": ["W2#01"]}, IDS)[0] is None


# --- chaîne complète avec LLM simulés -------------------------------------------------

def llm(model, responses, calls):
    seq = iter(responses)

    def handler(req):
        calls.append((model, json.loads(req.content)))
        return httpx.Response(200, json={"model": model, "usage": {"total_tokens": 3},
                                         "choices": [{"message": {"content": json.dumps(next(seq))}}]})
    return LLMClient("https://api.groq.com/openai/v1", model, "K", transport=httpx.MockTransport(handler),
                     sleep=lambda s: None, max_retries=0)


def test_build_synthesis_end_to_end():
    claims = [rec("W1#01", "There is a trade-off between accuracy and interpretability."),
              rec("W2#01", "Prototype models are accurate and explainable."),
              rec("W3#01", "Explanation evaluation is open.", kind="opinion"),
              rec("W4#01", "Evaluation of explanations remains open."),
              rec("W5#01", "This review covers 40 papers.", kind="description"),
              rec("W6#01", "Unrelated isolated claim.")]
    calls = []
    writer = llm("w", [
        {"themes": [{"id": "T1", "label": "Accuracy vs interpretability", "definition": "d"},
                    {"id": "T2", "label": "Evaluation", "definition": "d"},
                    {"id": "T3", "label": "Single", "definition": "d"}]},
        {"assignments": [{"claim_id": "W1#01", "theme_id": "T1"}, {"claim_id": "W2#01", "theme_id": "T1"},
                         {"claim_id": "W3#01", "theme_id": "T2"}, {"claim_id": "W4#01", "theme_id": "T2"},
                         {"claim_id": "W6#01", "theme_id": "T3"}, {"claim_id": "W5#01", "theme_id": "T1"}]},
        {"summary": [{"text": "W1 reports a trade-off; W2 reports accurate prototypes.", "claim_ids": ["W1#01", "W2#01"]},
                     {"text": "There is a consensus on X.", "claim_ids": ["W1#01"]}],
         "relations": [{"kind": "contradiction", "topic": "Is the trade-off inevitable?", "side_a": ["W1#01"],
                        "side_b": ["W2#01"], "explanation": "e", "conditions": "general claim vs specific model"}]},
        {"shared_points": [{"text": "Two papers say evaluation is open.", "claim_ids": ["W3#01", "W4#01"]}],
         "relations": [{"kind": "contradiction", "topic": "t", "side_a": ["W3#01"], "side_b": ["W4#01"],
                        "explanation": "e", "conditions": "c"}]},
    ], calls)
    critic = llm("c", [{"verdicts": [{"id": 1, "verdict": "contradiction", "reason": "cannot both hold"},
                                     {"id": 2, "verdict": "compatible", "reason": "they agree"}]}], calls)
    s = build_synthesis("S", "fiche-v5", claims, {}, writer, critic)

    assert [t.theme.label for t in s.themes] == ["Accuracy vs interpretability", "Evaluation"]  # T3 : 1 article
    assert "W6#01" in s.unassigned_claim_ids and s.description_claim_ids == ["W5#01"]
    assert "W5#01" not in s.themes[0].theme.claim_ids  # une description n'entre jamais dans un thème
    t1, t2 = s.themes
    assert len(t1.summary) == 1 and any("F12" in r.reason for r in t1.rejected)
    assert t1.relations[0].validation == "contradiction"
    assert t2.relations == [] and any("compatible" in r.reason for r in t2.rejected)
    assert t2.shared_points[0].n_papers == 2
    assert s.papers_in_themes == 4 and s.writer_model == "w" and s.validator_model == "c"
    assert [m for m, _ in calls] == ["w", "w", "w", "w", "c"]

    md = render_markdown(s, {c.claim_id: c for c in claims})
    assert "Contradiction : Is the trade-off inevitable?" in md and "general claim vs specific model" in md
    assert "pas un consensus" in md and "consensus on X" not in md
    assert "aucun résultat rapporté" not in md  # chaque thème contient au moins un résultat


def test_theme_without_results_is_flagged():
    from sciforecast.synthesis.fusion import Synthesis, ThemeSynthesis

    ts = ThemeSynthesis(theme=Theme(theme_id="T1", label="Opinions only", definition="d",
                                    claim_ids=["W1#01", "W2#01"]), n_papers=2, evidence={"opinion": 2})
    s = Synthesis(session_id="S", fiches_version="v", themes=[ts], unassigned_claim_ids=[], description_claim_ids=[],
                  duplicate_claim_ids={}, papers_total=2, papers_in_themes=2, writer_model="w", validator_model="c",
                  generated_at=datetime(2026, 1, 1, tzinfo=timezone.utc))
    by_id = {"W1#01": rec("W1#01", "a", kind="opinion"), "W2#01": rec("W2#01", "b", kind="opinion")}
    assert "aucun résultat rapporté" in render_markdown(s, by_id)
