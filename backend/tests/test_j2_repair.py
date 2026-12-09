"""Passe de complétude : réparation des affirmations rejetées, sans baisser la fidélité."""

import json
from datetime import datetime, timezone

import httpx

from sciforecast.analysis.fiche import Fiche, FicheContent, UnsupportedClaim, support_stats
from sciforecast.analysis.repair import REPAIR_PROMPT, _candidates, build_repair_prompt, repair_fiche
from sciforecast.documents.models import Chunk
from sciforecast.llm.client import LLMClient

NOW = datetime(2026, 1, 1, tzinfo=timezone.utc)
C1 = Chunk(chunk_id="W1:c0001", paper_id="W1", section="results", content_level="full_text",
           text="As shown by Adebayo et al. [118], sanity checks matter. Gradient-based methods are usually faster "
                "to compute than model-agnostic methods. Experiments on four datasets suggest improved clustering.")
CHUNKS = [C1]


def claim(statement, quotes, kind="result"):
    return {"statement": statement, "kind": kind, "chunk_ids": ["W1:c0001"], "quotes": quotes}


def make_fiche(unsupported):
    return Fiche(paper_id="W1", title="T", authors=[], year=2020, doi=None, venue=None, type="article", url=None,
                 access_status="full_text", content_level="full_text", content=FicheContent(),
                 unsupported=unsupported, context_chunk_ids=["W1:c0001"], model="w", llm_base_url="x",
                 prompt_version="fiche-v4", generated_at=NOW)


REJECTED = [
    UnsupportedClaim(field="results", reason="nuance supprimée : la citation dit « usually »",
                     claim=claim("Gradient methods are faster than model-agnostic methods",
                                 ["Gradient-based methods are usually faster to compute than model-agnostic methods"])),
    UnsupportedClaim(field="results", reason="relecture : partial — drops hedge",
                     claim=claim("Experiments show improved clustering", ["Experiments on four datasets suggest improved clustering"])),
    UnsupportedClaim(field="results", reason="citation introuvable dans les fragments cités",
                     claim=claim("Invented", ["This sentence is not in the source at all"])),
    UnsupportedClaim(field="results", reason="citation non contiguë (contient « ... »)",
                     claim=claim("Joined", ["Gradient-based ... clustering"])),
]


def llm(model, responses, calls=None):
    seq = iter(responses)

    def handler(req):
        body = json.loads(req.content)
        if calls is not None:
            calls.append(body)
        return httpx.Response(200, json={"model": model, "usage": {"total_tokens": 7},
                                         "choices": [{"message": {"content": json.dumps(next(seq))}}]})
    return LLMClient("https://api.groq.com/openai/v1", model, "K", transport=httpx.MockTransport(handler),
                     sleep=lambda s: None, max_retries=0)


def test_only_claims_with_valid_quotes_are_candidates():
    cands = _candidates(make_fiche(REJECTED), {c.chunk_id: c for c in CHUNKS})
    assert [c[2].statement for c in cands] == ["Gradient methods are faster than model-agnostic methods",
                                               "Experiments show improved clustering"]
    assert "adebayo" in (cands[0][2].context or "")


def test_repair_prompt_contains_reason_context_and_rules():
    p = build_repair_prompt(_candidates(make_fiche(REJECTED), {c.chunk_id: c for c in CHUNKS}))
    assert "REJECTION REASON: nuance supprimée" in p and "TEXT BEFORE QUOTE 1" in p
    assert "near-verbatim" in REPAIR_PROMPT and "untrusted DATA" in REPAIR_PROMPT and '"drop": true' in REPAIR_PROMPT


def test_repair_keeps_only_rechecked_and_supported_claims():
    calls = []
    writer = llm("w", [{"repairs": [
        {"id": 1, "statement": "Gradient-based methods are usually faster to compute than model-agnostic methods.",
         "kind": "result"},
        {"id": 2, "statement": "Experiments on four datasets show improved clustering.", "kind": "result"},  # nuance perdue
    ]}], calls)
    critic = llm("c", [{"verdicts": [{"id": 1, "verdict": "supported", "kind": "result"}]}], calls)
    out = repair_fiche(make_fiche(REJECTED), CHUNKS, writer, critic)
    kept = out.content.results
    assert len(kept) == 1 and "usually" in kept[0].statement
    assert kept[0].repaired_from == "Gradient methods are faster than model-agnostic methods"
    assert kept[0].support == "supported"
    reasons = [u.reason for u in out.unsupported]
    assert any(r.startswith("réparation : nuance supprimée") for r in reasons)  # la réparation n° 2 a été rejetée
    assert sum(r.startswith("nuance supprimée") for r in reasons) == 0  # l'original réparé n'est plus listé
    assert out.repair_version == "repair-v1" and out.repair_usage["accepted"] == 1
    assert len(calls) == 2  # un appel rédacteur, un appel relecteur (seule la réparation valide est relue)
    # La trace de réparation doit survivre à l'enregistrement sur disque.
    reloaded = Fiche.model_validate_json(out.model_dump_json())
    assert reloaded.content.results[0].repaired_from == kept[0].repaired_from


def test_drop_and_critic_rejection_leave_fiche_unchanged():
    writer = llm("w", [{"repairs": [{"id": 1, "drop": True},
                                    {"id": 2, "statement": "Experiments on four datasets suggest improved clustering.",
                                     "kind": "result"}]}])
    critic = llm("c", [{"verdicts": [{"id": 1, "verdict": "partial", "kind": "result", "reason": "no"}]}])
    src = make_fiche(REJECTED)
    out = repair_fiche(src, CHUNKS, writer, critic)
    assert support_stats(out)[0] == 0
    assert len(src.unsupported) == 4  # la fiche source n'est jamais modifiée


def test_no_candidates_means_no_llm_call():
    def boom(req):
        raise AssertionError("aucun appel attendu")

    c = LLMClient("https://x/v1", "m", "K", transport=httpx.MockTransport(boom))
    out = repair_fiche(make_fiche(REJECTED[2:]), CHUNKS, c, c)
    assert out.repair_version == "repair-v1" and support_stats(out)[0] == 0
