"""Suggestions de requête pendant la saisie : filtrage, repli en cas de faute, passage par collection-service."""

import httpx
from fastapi.testclient import TestClient
from pydantic import SecretStr

from conftest import authenticated_app as create_app
from sciforecast.config import Settings
from sciforecast.connectors.openalex import OpenAlexClient
from sciforecast.connectors.suggest import suggest
from sciforecast.services import collection as collection_service

KEYWORDS = [("deep learning", 5000), ("deep reinforcement learning", 800), ("deep lake, drilling", 3),
            ("empty", 0), ("graph neural networks", 900)]


def handler(req):
    """Comme OpenAlex : complète un début de mot, sans corriger les fautes."""
    q = req.url.params["q"].lower()
    return httpx.Response(200, json={"results": [{"display_name": n, "works_count": w}
                                                 for n, w in KEYWORDS if n.startswith(q)]})


def client(h=handler):
    return OpenAlexClient(transport=httpx.MockTransport(h), sleep=lambda s: None, max_retries=0)


def settings(data, **kw):
    return Settings(sciforecast_data_dir=data, openalex_api_key=SecretStr("k"), _env_file=None,
                    SCIFORECAST_INTERNAL_TOKEN="interne", **kw)


def test_suggest_keeps_usable_labels_only():
    out = suggest(client(), "  deep  ")
    assert [s["label"] for s in out] == ["deep learning", "deep reinforcement learning"]  # virgule exclue
    assert not out[0]["corrected"] and out[0]["works_count"] == 5000


def test_suggest_recovers_from_a_typo_without_unrelated_terms():
    out = suggest(client(), "deep lerning")
    assert out[0] == {"label": "deep learning", "works_count": 5000, "corrected": True}
    assert all(s["label"] != "deep lake, drilling" for s in out)
    assert suggest(client(), "zzzzzzzz") == []


def test_api_delegates_to_collection_service_with_tokens(tmp_path):
    svc = collection_service.create_app(settings(tmp_path), client_factory=client)
    assert TestClient(svc).get("/suggest", params={"q": "deep"}).status_code == 401
    orch = create_app(settings(tmp_path, SCIFORECAST_COLLECTION_URL="http://collection:8092",
                               SCIFORECAST_API_TOKEN="jeton"), service_transport=httpx.ASGITransport(app=svc))
    c = TestClient(orch)
    assert c.get("/suggestions", params={"q": "deep"}).status_code == 401
    h = {"Authorization": "Bearer jeton"}
    assert c.get("/suggestions", params={"q": "de"}, headers=h).status_code == 422
    r = c.get("/suggestions", params={"q": "deep"}, headers=h)
    assert r.json()["suggestions"][0]["label"] == "deep learning"


def test_openalex_failure_gives_an_empty_list(tmp_path):
    down = lambda: client(lambda r: httpx.Response(429))
    c = TestClient(create_app(settings(tmp_path), client_factory=down))
    r = c.get("/suggestions", params={"q": "deep"})
    assert r.status_code == 200 and r.json() == {"suggestions": []}
