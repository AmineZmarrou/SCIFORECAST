"""J3 : fusion des connaissances (F10, F11, F12), synthesis-v2."""

import json
from datetime import datetime, timezone

import httpx
import pytest

from sciforecast.llm.client import LLMClient
from sciforecast.synthesis.claims import ClaimRecord
from sciforecast.synthesis.cluster import average_linkage, cluster_claims, content_text, find_duplicates, normalize
from sciforecast.synthesis.fusion import (
    ANALYSE_PROMPT, SENTENCE_PROMPT, Sentence, Synthesis, Theme, ThemeSynthesis, build_synthesis, check_relation,
    check_sentences,
    check_sentence, consensus_violation, coverage_trace, render_markdown,
)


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
    assert find_duplicates(claims, [[1, 0], [1, 0.01], [1, 0]]) == {"W1#02": "W1#01"}


def test_cluster_keeps_descriptions_apart_and_requires_two_papers():
    claims = [rec("W1#01", "x"), rec("W2#01", "x"), rec("W3#01", "y"), rec("W4#01", "d", kind="description")]
    themes, isolated, desc = cluster_claims(claims, [[1, 0], [1, 0], [0, 1], [1, 0]], threshold=0.1)
    assert [[c.claim_id for c in t] for t in themes] == [["W1#01", "W2#01"]]
    assert [c.claim_id for c in isolated] == ["W3#01"] and [c.claim_id for c in desc] == ["W4#01"]


# --- filtre de consensus (F12) : tests appariés -------------------------------------

@pytest.mark.parametrize(("asserted", "negated"), [
    ("The question is settled.", "The question is not settled."),
    ("There is a consensus that SHAP is unstable.", "There is no consensus on whether SHAP is stable."),
    ("It is well-established that X.", "It is far from well-established that X."),
    ("The issue has been resolved.", "The issue has not been resolved."),
    ("There is general agreement on X.", "There is a lack of general agreement on X."),
])
def test_consensus_filter_paired(asserted, negated):
    assert consensus_violation(asserted) is not None, asserted
    assert consensus_violation(negated) is None, negated


@pytest.mark.parametrize("text", ["Most studies agree that X.", "The literature shows that X.",
                                  "Researchers unanimously report X.", "This is settled science."])
def test_consensus_filter_rejects(text):
    assert consensus_violation(text) is not None


@pytest.mark.parametrize("text", ["The definition of explanation remains unsettled.",
                                  "Whether explanations increase trust is yet to be settled.",
                                  "Two papers report that evaluation is still open."])
def test_consensus_filter_allows(text):
    assert consensus_violation(text) is None


# --- contrôles déterministes ---------------------------------------------------------

IDS = {"W1#01", "W1#02", "W2#01", "W3#01"}


def test_sentence_needs_sources_from_theme():
    assert check_sentence({"text": "X", "claim_ids": []}, IDS)[1] == "aucune source citée"
    assert "hors du thème" in check_sentence({"text": "X", "claim_ids": ["W9#01"]}, IDS)[1]
    s, why = check_sentence({"text": "Two papers report X.", "claim_ids": ["W1#01", "W2#01", "W1#01"]}, IDS)
    assert why is None and s.claim_ids == ["W1#01", "W2#01"] and s.n_papers == 2


def test_shared_point_needs_two_distinct_papers():
    s, why = check_sentence({"text": "Shared.", "claim_ids": ["W1#01", "W1#02"]}, IDS, min_papers=2)
    assert s is None and "au moins 2 requis" in why
    s, why = check_sentence({"text": "Shared.", "claim_ids": ["W1#01", "W2#01"]}, IDS, min_papers=2)
    assert why is None and s.n_papers == 2


def test_relation_checks():
    ok, why = check_relation({"kind": "contradiction", "topic": "t", "side_a": ["W1#01"], "side_b": ["W2#01"],
                              "explanation": "e", "conditions": "different domains"}, IDS)
    assert why is None and ok.conditions == "different domains" and ok.origin == "theme"
    assert check_relation({"kind": "contradiction", "side_a": ["W1#01"], "side_b": []}, IDS)[1] == "un des deux côtés est vide"
    assert "partagent" in check_relation({"kind": "nuance", "side_a": ["W1#01"], "side_b": ["W1#01", "W2#01"]}, IDS)[1]
    assert "inconnus" in check_relation({"kind": "nuance", "side_a": ["W1#01"], "side_b": ["W7#01"]}, IDS)[1]
    assert "même article" in check_relation({"kind": "nuance", "side_a": ["W1#01"], "side_b": ["W1#02"]}, IDS)[1]
    assert check_relation({"kind": None, "side_a": ["W1#01"], "side_b": ["W2#01"]}, IDS)[0] is None


def test_prompts_state_strength_rules():
    assert "never \"X shows / measured / observed\"" in ANALYSE_PROMPT
    assert "AT LEAST TWO DIFFERENT PAPERS" in ANALYSE_PROMPT
    assert "argues that explanations increase trust" in SENTENCE_PROMPT and "needs a \"result\" claim" in SENTENCE_PROMPT


# --- chaîne complète avec LLM simulés -------------------------------------------------

def llm(model, responses, calls):
    seq = iter(responses)

    def handler(req):
        calls.append((model, json.loads(req.content)))
        return httpx.Response(200, json={"model": model, "usage": {"total_tokens": 3},
                                         "choices": [{"message": {"content": json.dumps(next(seq))}}]})
    return LLMClient("https://api.groq.com/openai/v1", model, "K", transport=httpx.MockTransport(handler),
                     sleep=lambda s: None, max_retries=0)


CLAIMS = [rec("W1#01", "There is a trade-off between accuracy and interpretability."),
          rec("W2#01", "Prototype models are accurate and explainable."),
          rec("W3#01", "Explanation evaluation is open.", kind="opinion"),
          rec("W4#01", "Evaluation of explanations remains open."),
          rec("W5#01", "This review covers 40 papers on evaluation.", kind="description"),
          rec("W6#01", "Unrelated isolated claim."),
          rec("W7#01", "Explanations always increase trust.", kind="opinion")]


NO_REASSIGN = {"assignments": [{"claim_id": "W6#01", "theme_id": "none"}, {"claim_id": "W7#01", "theme_id": "none"}]}


RELATION_TEXTS_OK = {"verdicts": [{"id": 1, "verdict": "supported"}, {"id": 2, "verdict": "supported"}]}


def run_pipeline(reassign=NO_REASSIGN, extra_writer=(), extra_critic=(), relation_texts=RELATION_TEXTS_OK):
    calls = []
    writer = llm("w", [
        {"themes": [{"id": "T1", "label": "Accuracy vs interpretability", "definition": "d"},
                    {"id": "T2", "label": "Evaluation", "definition": "d"},
                    {"id": "T3", "label": "Single", "definition": "d"}]},
        {"assignments": [{"claim_id": "W1#01", "theme_id": "T1"},
                         {"claim_id": "W2#01", "theme_id": "T2", "second_theme_id": "T1", "reason": "opposes W1"},
                         {"claim_id": "W3#01", "theme_id": "T2"}, {"claim_id": "W4#01", "theme_id": "T2"},
                         {"claim_id": "W5#01", "theme_id": "T2"}, {"claim_id": "W6#01", "theme_id": "T3"},
                         {"claim_id": "W7#01", "theme_id": "none"}]},
        reassign,
        {"summary": [{"text": "W1 reports a trade-off; W2 reports accurate prototypes.", "claim_ids": ["W1#01", "W2#01"]},
                     {"text": "There is a consensus on X.", "claim_ids": ["W1#01"]}],
         "shared_points": [{"text": "Only one paper.", "claim_ids": ["W1#01"]}],
         "relations": [{"kind": "contradiction", "topic": "Is the trade-off inevitable?", "side_a": ["W1#01"],
                        "side_b": ["W2#01"], "explanation": "e", "conditions": "general claim vs specific model"}]},
        {"shared_points": [{"text": "Two papers say evaluation is open.", "claim_ids": ["W3#01", "W4#01"]}],
         "summary": [{"text": "W5 reviews 40 papers on evaluation.", "claim_ids": ["W5#01"]},
                     {"text": "W3 measured that evaluation is open.", "claim_ids": ["W3#01"]}],
         "relations": [{"kind": "contradiction", "topic": "t", "side_a": ["W3#01"], "side_b": ["W4#01"],
                        "explanation": "e", "conditions": "c"}]},
        {"relations": [{"kind": "contradiction", "topic": "Trust", "side_a": ["W7#01"], "side_b": ["W3#01"],
                        "explanation": "e", "conditions": "c"},
                       {"kind": "nuance", "topic": "bad", "side_a": ["W5#01"], "side_b": ["W1#01"]}]},
        {"relations": []},  # synthesis-v5 : nouvelle demande pour la relation mal formée (W5#01)
        *extra_writer,
    ], calls)
    critic = llm("c", [
        {"verdicts": [{"id": 1, "verdict": "contradiction", "reason": "cannot both hold"},
                      {"id": 2, "verdict": "compatible", "reason": "they agree"},
                      {"id": 3, "verdict": "nuance", "reason": "different evidence"}]},
        # ordre : T1 synthèse ; T2 synthèse (W5, W3) ; T2 point partagé
        {"verdicts": [{"id": 1, "verdict": "supported"}, {"id": 2, "verdict": "supported"},
                      {"id": 3, "verdict": "partial", "reason": "opinion presented as measurement"},
                      {"id": 4, "verdict": "supported"}]},
        relation_texts,  # synthesis-v4 : explications des relations gardées (T1, puis entre thèmes)
        *extra_critic,
    ], calls)
    return build_synthesis("S", "fiche-v5", CLAIMS, {}, writer, critic), calls


def test_build_synthesis_end_to_end():
    s, calls = run_pipeline()
    # thèmes, affectation, seconde affectation (W6, W7 hors thèmes), 2 analyses, tensions ; aucun apport à écrire
    assert [m for m, _ in calls] == ["w", "w", "w", "w", "w", "w", "w", "c", "c", "c"]
    assert "W6#01" in calls[2][1]["messages"][1]["content"] and "W1#01" not in calls[2][1]["messages"][1]["content"]
    assert s.version == "synthesis-v5"
    assert s.themes[0].relations[0].explanation_check == "supported"
    assert [t.theme.label for t in s.themes] == ["Accuracy vs interpretability", "Evaluation"]  # T3 : 1 article
    t1, t2 = s.themes
    assert t1.theme.secondary_claim_ids == ["W2#01"] and t1.n_papers == 2  # second thème justifié
    assert "W5#01" in t2.theme.claim_ids and s.description_claim_ids == []
    assert "W6#01" in s.unassigned_claim_ids and "W7#01" in s.unassigned_claim_ids

    assert len(t1.summary) == 1 and t1.shared_points == []
    reasons = " | ".join(r.reason for r in t1.rejected)
    assert "F12" in reasons and "au moins 2 requis" in reasons
    assert t1.relations[0].validation == "contradiction"

    assert t2.relations == [] and any("compatible" in r.reason for r in t2.rejected)
    assert [x.text for x in t2.summary] == ["W5 reviews 40 papers on evaluation."]
    assert any("opinion presented as measurement" in r.reason for r in t2.rejected)
    assert t2.shared_points[0].n_papers == 2 and t2.shared_points[0].check == "supported"

    assert [r.topic for r in s.cross_relations] == ["Trust"] and s.cross_relations[0].kind == "nuance"
    assert s.cross_relations[0].origin == "cross"
    # Une description (W5#01) ne peut pas servir de côté dans une tension entre thèmes.
    assert any("inconnus" in r.reason and "W5#01" in r.reason for r in s.cross_rejected)


def test_coverage_trace_and_rendering():
    s, _ = run_pipeline()
    trace = {r["paper_id"]: r for r in coverage_trace(s, CLAIMS)}
    assert trace["W1"]["status"] == "cité" and trace["W5"]["status"] == "cité"
    assert trace["W6"]["status"] == "non cité" and "aucune affirmation affectée" in trace["W6"]["reason"]
    assert trace["W7"]["status"] == "cité"  # cité par la relation entre thèmes
    md = render_markdown(s, {c.claim_id: c for c in CLAIMS}, list(trace.values()))
    assert "Contradiction : Is the trade-off inevitable?" in md and "general claim vs specific model" in md
    assert "Tensions entre thèmes" in md and "trouvée entre thèmes" in md
    assert "articles cités sur 7" in md and "consensus on X" not in md


def test_coverage_passes_reassign_and_contributions():
    s, calls = run_pipeline(
        reassign={"assignments": [{"claim_id": "W6#01", "theme_id": "T2"}, {"claim_id": "W7#01", "theme_id": "T9"}]},
        extra_writer=[{"contributions": [
            {"text": "W6 and W1 agree.", "claim_ids": ["W6#01", "W1#01"]},          # hors de l'article : rejetée
            {"text": "W6 reports an isolated claim.", "claim_ids": ["W6#01"]},
            {"text": "W6 also reports more.", "claim_ids": ["W6#01"]},              # au-delà de 2 : ignorée
        ]}],
        extra_critic=[{"verdicts": [{"id": 1, "verdict": "supported"}]}])
    t2 = s.themes[1]
    assert "W6#01" in t2.theme.claim_ids and "W6#01" not in s.unassigned_claim_ids   # thème inconnu T9 ignoré
    assert "W7#01" in s.unassigned_claim_ids
    assert [x.text for x in t2.contributions] == ["W6 reports an isolated claim."]
    assert t2.contributions[0].check == "supported"
    reasons = " | ".join(r.reason for r in t2.rejected if r.item.get("section") == "contributions")
    assert "hors du thème" in reasons and "also reports more" not in json.dumps([r.item for r in t2.rejected])
    # l'apport n'est demandé que pour l'article non cité, avec ses seules affirmations
    assert [m for m, _ in calls] == ["w"] * 7 + ["c", "c", "c", "w", "c"]
    contrib_call = calls[10][1]["messages"][1]["content"]
    assert "Paper W6" in contrib_call and "W3#01" not in contrib_call
    trace = {r["paper_id"]: r for r in coverage_trace(s, CLAIMS)}
    assert trace["W6"]["status"] == "cité"
    assert "Autres apports d'articles" in render_markdown(s, {c.claim_id: c for c in CLAIMS})


def test_contribution_rewritten_once_then_dropped():
    s, calls = run_pipeline(
        reassign={"assignments": [{"claim_id": "W6#01", "theme_id": "T2"}]},
        extra_writer=[{"contributions": [{"text": "W6 shows X.", "claim_ids": ["W6#01"]}]},
                      {"contributions": [{"text": "W6 proves X.", "claim_ids": ["W6#01"]}]}],
        extra_critic=[{"verdicts": [{"id": 1, "verdict": "partial", "reason": "too strong"}]},
                      {"verdicts": [{"id": 1, "verdict": "partial", "reason": "still too strong"}]}])
    assert [m for m, _ in calls][-4:] == ["w", "c", "w", "c"]  # une seule réécriture
    retry = calls[-2][1]["messages"][1]["content"]
    assert "W6 shows X." in retry and "too strong" in retry
    assert s.themes[1].contributions == []
    assert any("still too strong" in r.reason for r in s.themes[1].rejected)
    assert {r["paper_id"]: r for r in coverage_trace(s, CLAIMS)}["W6"]["status"] == "non cité"


def test_contribution_rewrite_can_be_kept():
    s, _ = run_pipeline(
        reassign={"assignments": [{"claim_id": "W6#01", "theme_id": "T2"}]},
        extra_writer=[{"contributions": [{"text": "W6 shows X.", "claim_ids": ["W6#01"]}]},
                      {"contributions": [{"text": "W6 reports X.", "claim_ids": ["W6#01"]}]}],
        extra_critic=[{"verdicts": [{"id": 1, "verdict": "partial", "reason": "too strong"}]},
                      {"verdicts": [{"id": 1, "verdict": "supported"}]}])
    assert [x.text for x in s.themes[1].contributions] == ["W6 reports X."]


def test_relation_with_unfaithful_explanation_is_dropped():
    s, _ = run_pipeline(relation_texts={"verdicts": [{"id": 1, "verdict": "partial", "reason": "adds a trade-off"},
                                                     {"id": 2, "verdict": "supported"}]})
    assert s.themes[0].relations == []
    assert any("adds a trade-off" in r.reason for r in s.themes[0].rejected)
    assert [r.topic for r in s.cross_relations] == ["Trust"]
    # W1 et W2 restent cités par la phrase de synthèse de T1
    assert {r["paper_id"]: r for r in coverage_trace(s, CLAIMS)}["W2"]["status"] == "cité"


def test_second_reviewer_must_also_accept():
    calls = []
    by_id = {c.claim_id: c for c in CLAIMS}
    first = llm("c", [{"verdicts": [{"id": 1, "verdict": "supported"}, {"id": 2, "verdict": "supported"},
                                    {"id": 3, "verdict": "partial", "reason": "first says no"}]}], calls)
    second = llm("w", [{"verdicts": [{"id": 1, "verdict": "supported"},
                                     {"id": 2, "verdict": "partial", "reason": "adds a consequence"}]}], calls)
    sents = [Sentence(text=t, claim_ids=["W1#01"]) for t in ("a", "b", "c")]
    check_sentences(sents, by_id, first, second)
    assert [s.check for s in sents] == ["supported", "partial", "partial"]
    assert "second relecteur" in sents[1].check_note and "adds a consequence" in sents[1].check_note
    assert sents[2].check_note == "first says no"
    # le second relecteur ne voit que les phrases acceptées par le premier
    assert '"c"' not in json.dumps(calls[1][1]) and [m for m, _ in calls] == ["c", "w"]


def test_malformed_llm_items_are_ignored():
    from sciforecast.synthesis.fusion import assign_claims, propose_themes

    calls = []
    w = llm("w", [{"themes": ["T1", {"id": "T2", "label": "Evaluation", "definition": "d"}]},
                  {"assignments": ["W1#01", {"claim_id": "W2#01", "theme_id": "T2"}]}], calls)
    themes, _ = propose_themes(CLAIMS[:2], w)
    assert [t.theme_id for t in themes] == ["T2"]
    primary, _, _ = assign_claims(CLAIMS[:2], themes, w)
    assert primary == {"W2#01": "T2"}


def test_nuance_violation_v5():
    from sciforecast.synthesis.fusion import nuance_violation

    c = ["DP may reduce accuracy close to the baseline."]
    assert "atténuation" in nuance_violation("W1 reports that DP reduces accuracy.", c)
    assert nuance_violation("W1 reports that DP may reduce accuracy.", c) is None
    assert "quantificateur" in nuance_violation("DP often may reduce accuracy.", c)
    p = ["Accuracy reaches 91% with global epoch = 2 on Fashion-MNIST."]
    assert "epoch = 2" in nuance_violation("W1 reports 91% accuracy with limited global epochs.", p)
    assert nuance_violation("W1 reports 91% accuracy with 2 global epochs on Fashion-MNIST.", p) is None
    assert "absent" in nuance_violation("W1 reports 95% accuracy with 2 global epochs.", p)
    assert nuance_violation("W4123#02 reports 91% with 2 epochs.", p) is None   # identifiants ignorés


def test_malformed_relation_is_asked_again_once():
    from sciforecast.synthesis.fusion import repair_relations

    calls = []
    w = llm("w", [{"relations": [{"kind": "nuance", "topic": "t", "side_a": ["W1#01"], "side_b": ["W2#01"],
                                  "explanation": "e", "conditions": "c"},
                                 {"kind": "nuance", "topic": "t", "side_a": ["W1#01"], "side_b": ["W1#02"]}]}], calls)
    failed = [{"item": {"kind": "nuance", "side_a": ["DP reduces accuracy"], "side_b": ["W2#01"]},
               "reason": "identifiants inconnus ou hors du thème : ['DP reduces accuracy']"},
              {"item": {"kind": "nuance"}, "reason": "validation : compatible"}]
    fixed, again, _ = repair_relations(failed, {"W1#01", "W1#02", "W2#01"}, w, origin="theme")
    assert len(calls) == 1 and "Allowed claim ids: W1#01, W1#02, W2#01" in calls[0][1]["messages"][1]["content"]
    assert "validation : compatible" not in calls[0][1]["messages"][1]["content"]   # seules les erreurs de forme
    assert [(r.side_a, r.side_b) for r in fixed] == [(["W1#01"], ["W2#01"])]
    assert again == []                                     # 2e proposition au-delà du nombre demandé : ignorée
    assert repair_relations([failed[1]], {"W1#01"}, w, origin="theme") == ([], [], {}) and len(calls) == 1


def test_theme_without_results_is_flagged():
    ts = ThemeSynthesis(theme=Theme(theme_id="T1", label="Opinions only", definition="d",
                                    claim_ids=["W1#01", "W2#01"]), n_papers=2, evidence={"opinion": 2})
    s = Synthesis(session_id="S", fiches_version="v", themes=[ts], unassigned_claim_ids=[], description_claim_ids=[],
                  duplicate_claim_ids={}, papers_total=2, papers_in_themes=2, writer_model="w", validator_model="c",
                  generated_at=datetime(2026, 1, 1, tzinfo=timezone.utc))
    by_id = {"W1#01": rec("W1#01", "a", kind="opinion"), "W2#01": rec("W2#01", "b", kind="opinion")}
    assert "aucun résultat rapporté" in render_markdown(s, by_id)


# --- limite de tokens par requête (HTTP 413 du quota gratuit de Groq) -------------------

BIG = [rec(f"W{n}#01", f"Claim number {n} about graph neural networks " + "x" * 200) for n in range(1, 121)]


def _sent_tokens(body: dict) -> int:
    return sum(len(m["content"]) for m in body["messages"]) // 3 + body["max_tokens"]


def test_split_keeps_every_line_under_budget():
    from sciforecast.synthesis.fusion import _split

    lines = [f"line {n} " + "y" * (30 + n % 50) for n in range(200)]
    parts = _split(lines, 1000)
    assert [ln for p in parts for ln in p] == lines and len(parts) > 1
    assert all(sum(len(ln) // 3 + 1 for ln in p) <= 1000 for p in parts)
    assert _split(lines[:3], 1000) == [lines[:3]]


def test_large_corpus_themes_are_proposed_by_part_then_merged():
    from sciforecast.synthesis.fusion import REQUEST_TOKEN_BUDGET, propose_themes

    calls = []
    part = {"themes": [{"id": "T1", "label": "Molecular graphs", "definition": "d"}]}
    merged = {"themes": [{"id": "T1", "label": "Molecular graphs", "definition": "d"},
                         {"id": "T2", "label": "Benchmarks", "definition": "d"}]}

    def handler(req):
        body = json.loads(req.content)
        calls.append(("w", body))
        out = merged if "Candidate themes" in body["messages"][1]["content"] else part
        return httpx.Response(200, json={"model": "w", "usage": {"total_tokens": 3},
                                         "choices": [{"message": {"content": json.dumps(out)}}]})

    w = LLMClient("https://api.groq.com/openai/v1", "w", "K", transport=httpx.MockTransport(handler),
                  sleep=lambda s: None, max_retries=0)
    themes, usage = propose_themes(BIG, w)
    assert [t.label for t in themes] == ["Molecular graphs", "Benchmarks"]
    assert usage["parts"] == len(calls) - 1 >= 2
    assert all(_sent_tokens(b) <= REQUEST_TOKEN_BUDGET for _, b in calls)
    sent = "".join(b["messages"][1]["content"] for _, b in calls[:-1])
    assert all(c.claim_id in sent for c in BIG)                         # aucune affirmation oubliée
    assert "P1-T1: Molecular graphs" in calls[-1][1]["messages"][1]["content"]


def test_small_corpus_keeps_a_single_themes_request():
    from sciforecast.synthesis.fusion import propose_themes

    calls = []
    themes, usage = propose_themes(CLAIMS, llm("w", [{"themes": [{"id": "T1", "label": "L", "definition": "d"}]}],
                                               calls))
    assert len(calls) == 1 and "parts" not in usage and [t.theme_id for t in themes] == ["T1"]


def test_large_corpus_cross_relations_by_part_and_capped():
    from sciforecast.synthesis.fusion import MAX_CROSS_RELATIONS, REQUEST_TOKEN_BUDGET, find_cross_relations

    calls = []
    rels = {"relations": [{"kind": "nuance", "topic": f"t{k}", "side_a": [f"W{k}#01"], "side_b": [f"W{k + 1}#01"],
                           "explanation": "e", "conditions": "c"} for k in range(1, 7)]}
    w = llm("w", [rels] * 10, calls)
    kept, rejected, usage = find_cross_relations(BIG, {}, w)
    assert usage["parts"] == len(calls) >= 2
    assert all(_sent_tokens(b) <= REQUEST_TOKEN_BUDGET for _, b in calls)
    assert len(kept) == MAX_CROSS_RELATIONS
    assert sum("plafond" in r.reason for r in rejected) == 6 * len(calls) - MAX_CROSS_RELATIONS


def test_large_theme_analysis_stays_under_budget():
    from sciforecast.synthesis.fusion import REQUEST_TOKEN_BUDGET, analyse_theme

    calls = []
    theme = Theme(theme_id="T1", label="Big", definition="d", claim_ids=[c.claim_id for c in BIG])
    ts, _ = analyse_theme(theme, {c.claim_id: c for c in BIG},
                          llm("w", [{"summary": [{"text": "W120 reports x.", "claim_ids": ["W120#01"]},
                                                 {"text": "W1 reports x.", "claim_ids": ["W1#01"]}]}], calls))
    assert len(calls) == 1 and _sent_tokens(calls[0][1]) <= REQUEST_TOKEN_BUDGET
    assert "quote:" not in calls[0][1]["messages"][1]["content"]       # citations retirées d'abord
    # W120 n'a pas été envoyé : une phrase qui le cite est rejetée
    assert [s.text for s in ts.summary] == ["W1 reports x."] and ts.n_papers == 120


def test_413_cause_is_explained():
    from sciforecast.api.app import explain_failure

    msg = 'Synthèse interrompue : HTTP 413 : {"error":{"message":"Request too large for model"}}'
    assert "8 000 tokens" in explain_failure(msg)
