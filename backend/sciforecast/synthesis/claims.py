"""Affirmations des fiches validées, unité de travail de la fusion des connaissances (module 5)."""

from pathlib import Path

from pydantic import BaseModel

from ..analysis.fiche import Fiche


class ClaimRecord(BaseModel):
    claim_id: str          # « W3036453007#03 » : article + rang dans la fiche
    paper_id: str
    title: str
    year: int
    field: str             # objective, method, data_context, results, limitations, perspectives
    kind: str              # description, result, opinion, prediction
    statement: str
    quotes: list[str]
    chunk_ids: list[str]


def load_claims(fiches_dir: Path, *, abstracts: dict[str, str] | None = None) -> list[ClaimRecord]:
    from ..analysis.fiche import match_quote

    claims: list[ClaimRecord] = []
    for path in sorted(fiches_dir.glob("*.json")):
        fiche = Fiche.model_validate_json(path.read_text(encoding="utf-8"))
        if fiche.content_level != "abstract":
            continue
        if abstracts is not None and (fiche.critic_status != "done" or fiche.paper_id not in abstracts):
            continue
        for i, (field, c) in enumerate(fiche.content.items(), start=1):
            # Conserver les rangs d'origine même quand une affirmation ne passe plus le contrôle.
            if abstracts is not None and (not c.quotes or not c.chunk_ids or not c.statement.strip()
                    or not all(q.strip() and match_quote(q, [abstracts[fiche.paper_id]]) for q in c.quotes)):
                continue
            claims.append(ClaimRecord(
                claim_id=f"{fiche.paper_id}#{i:02d}", paper_id=fiche.paper_id, title=fiche.title, year=fiche.year,
                field=field, kind=c.kind, statement=c.statement, quotes=list(c.quotes), chunk_ids=list(c.chunk_ids),
            ))
    return claims
