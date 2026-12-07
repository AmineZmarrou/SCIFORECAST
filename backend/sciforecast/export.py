"""Export du corpus (JSON + CSV) pour la reproductibilité (NF07)."""

import csv
import json
from pathlib import Path

from .collect import CollectionResult

CSV_FIELDS = [
    "rank", "openalex_id", "doi", "title", "publication_year", "publication_date", "type",
    "language", "venue", "first_author", "cited_by_count", "access_status", "oa_status",
    "license", "version", "is_preprint", "is_retracted", "is_pulled", "related_versions", "landing_page_url",
    "oa_url", "pdf_url", "has_abstract", "retrieved_at",
]


def _dump(path: Path, data: object) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, default=str), encoding="utf-8")


def export_corpus(result: CollectionResult, out_root: Path) -> Path:
    out = out_root / result.session.id
    out.mkdir(parents=True, exist_ok=True)

    _dump(out / "session.json", result.session.model_dump(mode="json"))
    _dump(out / "papers.json", [p.model_dump(mode="json") for p in result.papers])
    _dump(out / "duplicates.json", [d.model_dump(mode="json") for d in result.duplicates])
    _dump(out / "exclusions.json", [e.model_dump(mode="json") for e in result.exclusions])

    with (out / "papers.csv").open("w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.DictWriter(fh, fieldnames=CSV_FIELDS)
        writer.writeheader()
        for p in result.papers:
            row = p.model_dump(mode="json")
            row["first_author"] = p.authors[0] if p.authors else ""
            row["has_abstract"] = bool(p.abstract)
            row["related_versions"] = ";".join(p.related_versions)
            writer.writerow({k: row.get(k) for k in CSV_FIELDS})
    return out
