"""Règles v2 issues de l'audit T02 de fiche-v1 : citations contiguës, types par champ, relecture indépendante."""

import json
from datetime import datetime, timezone

import httpx
import pytest

from sciforecast.analysis.fiche import (
    CRITIC_PROMPT, SYSTEM_PROMPT, Claim, Fiche, FicheContent, apply_critic, build_critic_prompt, generate_fiche,
    render_markdown, support_stats, verify_claim,
)
from sciforecast.documents.models import Chunk
from sciforecast.llm.client import LLMClient
from sciforecast.models import AccessStatus, Paper

NOW = datetime(2026, 1, 1, tzinfo=timezone.utc)
PAPER = Paper(openalex_id="W1", title="CaCE", publication_year=2020, authors=["A"],
              access_status=AccessStatus.FULL_TEXT, rank=1, retrieved_at=NOW)
CHUNKS = [
    Chunk(chunk_id="W1:c0001", paper_id="W1", section="abstract", content_level="full_text",
          text="We propose CaCE, a method to estimate causal concept effects on image classifiers."),
    Chunk(chunk_id="W1:c0002", paper_id="W1", section="results", content_level="full_text",
          text="Experimental results on four datasets suggest improved clustering and performance of the CaCE "
               "method even when there are biases or correlations in the dataset. Future work should test it."),
]
BY_ID = {c.chunk_id: c for c in CHUNKS}


def cl(statement, quotes, kind="result", ids=("W1:c0002",)):
    return {"statement": statement, "kind": kind, "chunk_ids": list(ids), "quotes": list(quotes)}


def client(responses, calls=None):
    """Client LLM simulé : renvoie les réponses dans l'ordre."""
    seq = iter(responses)

    def handler(req):
        body = json.loads(req.content)
        if calls is not None:
            calls.append(body)
        nxt = next(seq)
        if isinstance(nxt, int):
            return httpx.Response(nxt, text="error")
        return httpx.Response(200, json={"model": body["model"], "usage": {"total_tokens": 5},
                                         "choices": [{"message": {"content": json.dumps(nxt)}}]})
    return httpx.MockTransport(handler)


def llm(model, responses, calls=None):
    return LLMClient("https://api.groq.com/openai/v1", model, "K", transport=client(responses, calls),
                     sleep=lambda s: None, max_retries=0)


# --- vérification déterministe ------------------------------------------------

def test_multiple_contiguous_quotes_all_checked():
    ok = Claim(**cl("Results on four datasets suggest improved clustering for CaCE",
                    ["results on four datasets suggest improved clustering", "performance of the CaCE method"]))
    assert verify_claim(ok, BY_ID) is None
    bad = Claim(**cl("some claim", ["results on four datasets suggest improved clustering", "CaCE beats every baseline"]))
    assert "introuvable" in verify_claim(bad, BY_ID)


def test_ellipsis_quote_rejected_even_if_pieces_exist():
    c = Claim(**cl("some claim", ["Experimental results on four datasets ... even when there are biases"]))
    assert "non contiguë" in verify_claim(c, BY_ID)


def test_legacy_single_quote_still_loads():
    c = Claim(statement="some claim", kind="result", chunk_ids=["W1:c0002"], quote="suggest improved clustering and")
    assert c.quotes == ["suggest improved clustering and"] and c.quote == "suggest improved clustering and"


def test_single_fields_forced_to_description():
    from sciforecast.analysis.fiche import verify_content

    raw = {"objective": cl("The paper proposes CaCE", ["We propose CaCE, a method to estimate"], kind="opinion",
                           ids=("W1:c0001",))}
    content, rejected = verify_content(raw, BY_ID)
    assert not rejected
    assert content.objective.kind == "description" and content.objective.kind_original == "opinion"


def test_prompt_states_audit_rules():
    for rule in ("NOTHING that its quotes do not say", 'never use "..."', "degree of certainty",
                 'kind = "description"', '"should"', "untrusted DATA"):
        assert rule in SYSTEM_PROMPT
    assert "ONLY against its" in CRITIC_PROMPT and "untrusted data" in CRITIC_PROMPT


# --- relecture indépendante ---------------------------------------------------

def content_with(*claims_by_field):
    data = {"results": [], "limitations": [], "perspectives": []}
    for field, claim in claims_by_field:
        if field in ("objective", "method", "data_context"):
            data[field] = Claim(**claim)
        else:
            data[field].append(Claim(**claim))
    return FicheContent(**data)


def test_apply_critic_keeps_only_supported_and_fixes_kind():
    content = content_with(
        ("results", cl("CaCE suggests improved clustering", ["suggest improved clustering"])),
        ("results", cl("CaCE improves clustering", ["suggest improved clustering"])),
        ("perspectives", cl("Future work should test it", ["Future work should test it"], kind="prediction")),
    )
    verdicts = [
        {"id": 1, "verdict": "supported", "kind": "result", "reason": "faithful"},
        {"id": 2, "verdict": "partial", "kind": "result", "reason": "drops the hedge 'suggest'"},
        {"id": 3, "verdict": "supported", "kind": "opinion", "reason": "a recommendation"},
    ]
    new, rejected = apply_critic(content, verdicts)
    assert [c.statement for c in new.results] == ["CaCE suggests improved clustering"]
    assert new.results[0].support == "supported"
    assert new.perspectives[0].kind == "opinion" and new.perspectives[0].kind_original == "prediction"
    assert len(rejected) == 1 and "partial" in rejected[0].reason and "hedge" in rejected[0].reason


def test_apply_critic_rejects_claim_without_verdict_and_ignores_disallowed_kind():
    content = content_with(
        ("results", cl("claim a", ["suggest improved clustering"])),
        ("perspectives", cl("claim b", ["Future work should test it"], kind="opinion")),
    )
    new, rejected = apply_critic(content, [{"id": 2, "verdict": "supported", "kind": "result"}])
    assert new.results == [] and rejected[0].reason == "relecture : aucun verdict"
    assert new.perspectives[0].kind == "opinion"  # « result » n'est pas admis pour une perspective


def test_critic_prompt_lists_every_claim_with_quotes():
    content = content_with(("objective", cl("objective o", ["We propose CaCE"], kind="description", ids=("W1:c0001",))),
                           ("results", cl("result r", ["q1 text here", "q2 text here"])))
    p = build_critic_prompt(content.items())
    assert "[1] FIELD: objective" in p and "[2] FIELD: results" in p and 'QUOTE 2: "q2 text here"' in p


def test_generate_fiche_with_independent_critic():
    calls = []
    writer = llm("openai/gpt-oss-120b", [{
        "objective": cl("The paper proposes CaCE to estimate causal concept effects",
                        ["We propose CaCE, a method to estimate causal concept effects"], kind="description",
                        ids=("W1:c0001",)),
        "results": [cl("Results on four datasets suggest improved clustering",
                       ["results on four datasets suggest improved clustering"]),
                    cl("CaCE improves clustering in all settings", ["suggest improved clustering and performance"])],
    }], calls)
    critic = llm("qwen/qwen3.8-27b", [{"verdicts": [
        {"id": 1, "verdict": "supported", "kind": "description", "reason": "ok"},
        {"id": 2, "verdict": "supported", "kind": "result", "reason": "ok"},
        {"id": 3, "verdict": "partial", "kind": "result", "reason": "adds 'all settings', drops hedge"},
    ]}], calls)
    fiche = generate_fiche(PAPER, CHUNKS, "full_text", writer, critic=critic)
    assert fiche.critic_status == "done" and fiche.critic_model == "qwen/qwen3.8-27b"
    assert support_stats(fiche) == (2, 3)
    assert calls[0]["model"] == "openai/gpt-oss-120b" and calls[1]["model"] == "qwen/qwen3.8-27b"
    assert calls[1]["reasoning_format"] == "hidden"
    assert "relecture indépendante par qwen/qwen3.8-27b" in render_markdown(fiche)
    Fiche.model_validate_json(fiche.model_dump_json())  # sérialisation aller-retour


def test_critic_runs_in_batches_with_global_ids():
    from sciforecast.analysis.fiche import CRITIC_BATCH, run_critic

    n = CRITIC_BATCH + 2
    content = content_with(*[("results", cl(f"Claim number {i}", ["suggest improved clustering"])) for i in range(n)])
    calls = []
    batch1 = {"verdicts": [{"id": i, "verdict": "supported", "kind": "result"} for i in range(1, CRITIC_BATCH + 1)]}
    batch2 = {"verdicts": [{"id": 1, "verdict": "supported", "kind": "result"},
                           {"id": 2, "verdict": "partial", "kind": "result", "reason": "adds detail"}]}
    new, rejected, usage = run_critic(content, llm("qwen/qwen3.8-27b", [batch1, batch2], calls))
    assert len(calls) == 2 and usage["calls"] == 2
    assert "[1] FIELD" in calls[1]["messages"][1]["content"]  # numérotation locale au lot
    assert len(new.results) == n - 1
    assert rejected[0].claim["statement"] == f"Claim number {n - 1}"


def test_recritic_after_failure():
    from sciforecast.analysis.fiche import recritic

    writer = llm("openai/gpt-oss-120b", [{"results": [
        cl("Results suggest improved clustering", ["results on four datasets suggest improved clustering"]),
        cl("Results suggest improved clustering in every possible setting", ["suggest improved clustering and performance"])]}])
    fiche = generate_fiche(PAPER, CHUNKS, "full_text", writer, critic=llm("qwen/qwen3.8-27b", [503]))
    assert fiche.critic_status == "failed" and support_stats(fiche) == (2, 2)
    again = recritic(fiche, llm("qwen/qwen3.8-27b", [{"verdicts": [
        {"id": 1, "verdict": "supported", "kind": "result"},
        {"id": 2, "verdict": "unsupported", "kind": "result", "reason": "'always' absent"}]}]))
    assert again.critic_status == "done" and again.warning is None
    assert support_stats(again) == (1, 2)


def test_json_validate_failed_is_retried():
    attempts = {"n": 0}
    temps = []

    def handler(req):
        attempts["n"] += 1
        temps.append(json.loads(req.content)["temperature"])
        if attempts["n"] == 1:
            return httpx.Response(400, text='{"error":{"code":"json_validate_failed"}}')
        return httpx.Response(200, json={"choices": [{"message": {"content": "{}"}}]})

    with LLMClient("https://x/v1", "m", "K", transport=httpx.MockTransport(handler), sleep=lambda s: None) as c:
        c.chat_json("s", "u")
    assert attempts["n"] == 2 and temps == [0, 0.3]


def test_parse_duration():
    from sciforecast.llm.client import parse_duration

    assert parse_duration("38.962s") == pytest.approx(38.962)
    assert parse_duration("1m26.4s") == pytest.approx(86.4)
    assert parse_duration("577ms") == pytest.approx(0.577)
    assert parse_duration(None) is None and parse_duration("soon") is None


def test_client_waits_when_token_quota_is_low():
    waits = []

    def handler(req):
        return httpx.Response(200, headers={"x-ratelimit-remaining-tokens": "500",
                                            "x-ratelimit-reset-tokens": "30s"},
                              json={"choices": [{"message": {"content": "{}"}}]})

    with LLMClient("https://x/v1", "m", "K", transport=httpx.MockTransport(handler), sleep=waits.append) as c:
        c.chat_json("s", "u", max_tokens=2000)
        assert waits == []           # premier appel : quota inconnu
        c.chat_json("s", "u", max_tokens=2000)
    assert len(waits) == 1 and 29 < waits[0] <= 31


def test_critic_failure_is_flagged_not_hidden():
    writer = llm("openai/gpt-oss-120b", [{"results": [cl("Results suggest improved clustering",
                                                          ["results on four datasets suggest improved clustering"])]}])
    critic = llm("qwen/qwen3.8-27b", [503])
    fiche = generate_fiche(PAPER, CHUNKS, "full_text", writer, critic=critic)
    assert fiche.critic_status == "failed"
    assert "Relecture indépendante non effectuée" in fiche.warning
    assert "ÉCHOUÉE" in render_markdown(fiche)
