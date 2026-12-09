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


def load_claims(fiches_dir: Path) -> list[ClaimRecord]:
    claims: list[ClaimRecord] = []
    for path in sorted(fiches_dir.glob("*.json")):
        fiche = Fiche.model_validate_json(path.read_text(encoding="utf-8"))
        for i, (field, c) in enumerate(fiche.content.items(), start=1):
            claims.append(ClaimRecord(
                claim_id=f"{fiche.paper_id}#{i:02d}", paper_id=fiche.paper_id, title=fiche.title, year=fiche.year,
                field=field, kind=c.kind, statement=c.statement, quotes=list(c.quotes), chunk_ids=list(c.chunk_ids),
            ))
    return claims
