from datetime import datetime, timezone
from typing import Any

import pytest

from sciforecast.models import AccessStatus, Paper


def make_work(n: int, **overrides: Any) -> dict[str, Any]:
    """Enregistrement OpenAlex minimal et réaliste."""
    work: dict[str, Any] = {
        "id": f"https://openalex.org/W{n}",
        "doi": f"https://doi.org/10.1000/xai.{n}",
        "title": f"Explainable AI study number {n} on model transparency",
        "publication_year": 2021,
        "publication_date": "2021-05-01",
        "type": "article",
        "language": "en",
        "cited_by_count": 10,
        "is_retracted": False,
        "ids": {"openalex": f"https://openalex.org/W{n}", "doi": f"https://doi.org/10.1000/xai.{n}"},
        "authorships": [{"author": {"display_name": "Ada Lovelace"}}],
        "abstract_inverted_index": {"We": [0], "explain": [1], "models": [2]},
        "open_access": {"is_oa": False, "oa_status": "closed", "oa_url": None},
        "best_oa_location": None,
        "primary_location": {
            "landing_page_url": f"https://doi.org/10.1000/xai.{n}",
            "license": None,
            "version": "publishedVersion",
            "source": {"display_name": "Journal of XAI"},
        },
    }
    work.update(overrides)
    return work


@pytest.fixture
def paper_factory():
    def _make(pid: str, **kw: Any) -> Paper:
        base = dict(
            openalex_id=pid,
            doi=f"10.1000/{pid.lower()}",
            title=f"A distinct title about explainability {pid}",
            publication_year=2021,
            authors=["Ada Lovelace"],
            access_status=AccessStatus.ABSTRACT_ONLY,
            rank=1,
            retrieved_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
        )
        base.update(kw)
        return Paper(**base)

    return _make


def authenticated_app(settings, *args, **kwargs):
    """Les tests métier sans jeton simulent un administrateur déjà connecté."""
    from sciforecast.api.app import create_app
    from sciforecast.api.auth import User, current_user

    app = create_app(settings, *args, **kwargs)
    if not settings.api_token:
        app.dependency_overrides[current_user] = lambda: User(email="test@example.org", role="admin")
    return app
