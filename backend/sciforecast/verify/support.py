"""Soutien textuel (F16) : chaque affirmation conservée d'une fiche est revérifiée par le code contre le texte
source (les citations sont retrouvées dans les fragments cités), et chaque identifiant cité par la synthèse
doit désigner une affirmation existante. Aucun appel à un LLM."""

from ..analysis.fiche import Fiche, verify_claim
from ..documents.models import Chunk


def check_fiche(fiche: Fiche, chunks: list[Chunk]) -> list[dict]:
    allowed = set(fiche.context_chunk_ids)
    by_id = {c.chunk_id: c for c in chunks if c.chunk_id in allowed}
    all_chunks = {c.chunk_id: c for c in chunks}
    out = []
    for rank, (field, claim) in enumerate(fiche.content.items(), start=1):
        problem = verify_claim(claim.model_copy(deep=True), by_id, all_chunks)
        out.append({"claim_id": f"{fiche.paper_id}#{rank:02d}", "field": field,
                    "status": "soutenue" if problem is None else "à revoir", "problem": problem})
    return out


def check_synthesis_ids(synthesis: dict, claim_ids: set[str]) -> list[str]:
    """Identifiants cités par la synthèse qui ne correspondent à aucune affirmation des fiches."""
    cited = set()
    for t in synthesis.get("themes") or []:
        for key in ("summary", "shared_points", "gaps", "contributions"):
            for x in t.get(key) or []:
                cited |= set(x["claim_ids"])
        for r in t.get("relations") or []:
            cited |= set(r["side_a"]) | set(r["side_b"])
    for r in synthesis.get("cross_relations") or []:
        cited |= set(r["side_a"]) | set(r["side_b"])
    return sorted(cited - claim_ids)
