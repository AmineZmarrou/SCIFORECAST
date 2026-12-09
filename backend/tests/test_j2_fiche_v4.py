"""Règles v4 issues de l'audit T02 de fiche-v3 : attribution aux travaux cités."""

from sciforecast.analysis.fiche import (
    CRITIC_PROMPT, SYSTEM_PROMPT, Claim, build_critic_prompt, build_user_prompt, previous_chunk, quote_context,
    verify_claim,
)
from sciforecast.documents.models import Chunk
from sciforecast.models import AccessStatus, Paper
from datetime import datetime, timezone

PAPER = Paper(openalex_id="W1", title="A survey", publication_year=2020, access_status=AccessStatus.FULL_TEXT,
              rank=1, retrieved_at=datetime(2026, 1, 1, tzinfo=timezone.utc))


def ch(n, text):
    return Chunk(chunk_id=f"W1:c{n:04d}", paper_id="W1", section="results", content_level="full_text", text=text)


C1 = ch(1, "Sanity checks were proposed by Adebayo et al. [118] to test saliency maps.")
C2 = ch(2, "The model randomization test compared trained and random weights. Authors found that GradCAM passed "
           "the sanity checks while Guided Backprop failed the tests.")
ALL = {c.chunk_id: c for c in (C1, C2)}


def test_previous_chunk_lookup():
    assert previous_chunk("W1:c0002", ALL) is C1
    assert previous_chunk("W1:c0001", ALL) is None
    assert previous_chunk("W1:c0002", None) is None


def test_preceding_text_marked_as_context_when_requested():
    p = build_user_prompt(PAPER, [C2], ALL)
    assert "<preceding_text_for_attribution_only>" in p and "Adebayo et al. [118]" in p
    assert build_user_prompt(PAPER, [C1, C2], ALL).count("preceding_text_for_attribution_only>") == 0
    assert "Adebayo et al. [118] found" in SYSTEM_PROMPT


def test_quote_from_preceding_text_is_rejected():
    c = Claim(statement="Adebayo et al. proposed sanity checks", kind="result", chunk_ids=["W1:c0002"],
              quotes=["Sanity checks were proposed by Adebayo et al."])
    assert "introuvable" in verify_claim(c, {"W1:c0002": C2}, ALL)


def test_context_includes_previous_chunk_and_reaches_critic():
    c = Claim(statement="Adebayo et al. [118] found that GradCAM passed the sanity checks", kind="result",
              chunk_ids=["W1:c0002"], quotes=["Authors found that GradCAM passed the sanity checks"])
    assert verify_claim(c, {"W1:c0002": C2}, ALL) is None
    assert "adebayo et al. [118]" in c.context
    p = build_critic_prompt([("results", c)])
    assert "TEXT BEFORE QUOTE 1" in p and "adebayo" in p
    assert "attribution" in CRITIC_PROMPT and "follow that link" in CRITIC_PROMPT


def test_context_found_for_normalized_quote():
    text = "Earlier [24] discussed it. The researchers in [24] provide a review12 of XAI in security settings."
    ctx = quote_context("The researchers in [24] provide a review of XAI in security settings", [text])
    assert ctx and "earlier [24]" in ctx


def test_writer_prompt_has_no_preceding_text():
    import json
    import httpx
    from sciforecast.analysis.fiche import generate_fiche
    from sciforecast.llm.client import LLMClient
    seen = []

    def handler(req):
        seen.append(json.loads(req.content)['messages'][1]['content'])
        return httpx.Response(200, json={'choices': [{'message': {'content': '{}'}}]})

    with LLMClient('https://x/v1', 'm', 'K', transport=httpx.MockTransport(handler)) as llm:
        generate_fiche(PAPER, [C1, C2], 'full_text', llm)
    assert 'preceding_text' not in seen[0]
