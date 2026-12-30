"""Mots-clés OpenAlex des articles : collecte, filtre « mot-clé commun » de la liste, complément des anciennes
sessions."""

import functools
import json
from datetime import datetime, timezone

import httpx
from fastapi.testclient import TestClient

from conftest import make_work
from sciforecast import cli
from conftest import authenticated_app as create_app
from sciforecast.config import Settings
from sciforecast.connectors.openalex import OpenAlexClient, parse_work
from sciforecast.models import Paper

SID = "20261229T161353Z-980ff3"
NOW = datetime(2026, 1, 1, tzinfo=timezone.utc)


def kw(*names):
    return [{"id": f"https://openalex.org/keywords/{i}", "display_name": n, "score": 0.9} for i, n in enumerate(names)]


def settings(data):
    return Settings(sciforecast_data_dir=data, _env_file=None)


def write_corpus(data, papers):
    c = data / "corpus" / SID
    c.mkdir(parents=True, exist_ok=True)
    (c / "session.json").write_text(json.dumps({
        "id": SID, "filters": {"query": "ai"}, "status": "completed", "started_at": "2026-12-29T16:13:53Z",
        "stats": {"retained": len(papers)}}), encoding="utf-8")
    (c / "papers.json").write_text(json.dumps(papers), encoding="utf-8")
    return c / "papers.json"


def paper(pid, rank, keywords=None, **extra):
    p = {"openalex_id": pid, "rank": rank, "title": f"Paper {pid}", "access_status": "abstract_only",
         "publication_year": 2026, "cited_by_count": 100 - rank, **extra}
    if keywords is not None:
        p["keywords"] = keywords
    return p


def test_collected_paper_keeps_openalex_keywords():
    w = make_work(1, keywords=kw("large language models", " fine-tuning ", "", "large language models"))
    assert parse_work(w, rank=1, retrieved_at=NOW).keywords == ["large language models", "fine-tuning"]
    assert parse_work(make_work(2), rank=1, retrieved_at=NOW).keywords == []
    # Un article enregistré avant l'ajout du champ reste lisible.
    old = Paper(openalex_id="W3", title="t", publication_year=2020, access_status="abstract_only", rank=1,
                retrieved_at=NOW)
    assert old.keywords == []


def test_shared_keywords_and_filter(tmp_path):
    write_corpus(tmp_path, [
        paper("W1", 1, ["large language models", "fine-tuning"]),
        paper("W2", 2, ["Large  Language Models", "AI governance"]),
        paper("W3", 3, ["AI governance", "large language models"], publication_year=2025),
        paper("W4", 4, ["drug repurposing"]),
    ])
    c = TestClient(create_app(settings(tmp_path)))
    r = c.get(f"/sessions/{SID}/papers").json()
    assert r["keywords_available"] is True
    # Casse et espaces ignorés ; un mot-clé d'un seul article n'est pas « commun ».
    assert r["shared_keywords"] == [{"keyword": "large language models", "count": 3},
                                    {"keyword": "AI governance", "count": 2}]
    ids = lambda **p: [x["openalex_id"] for x in c.get(f"/sessions/{SID}/papers", params=p).json()["items"]]  # noqa: E731
    assert ids(keyword="LARGE language models") == ["W1", "W2", "W3"]
    assert ids(keyword="ai governance", sort="citations") == ["W2", "W3"]
    assert ids(keyword="inconnu") == []
    # Les comptes suivent les autres filtres (ici l'année), pas le mot-clé choisi.
    r = c.get(f"/sessions/{SID}/papers", params={"year_min": 2026, "keyword": "AI governance"}).json()
    assert [x["openalex_id"] for x in r["items"]] == ["W2"]
    assert r["shared_keywords"] == [{"keyword": "large language models", "count": 2}]


def test_old_session_without_keywords(tmp_path):
    write_corpus(tmp_path, [paper("W1", 1), paper("W2", 2)])
    r = TestClient(create_app(settings(tmp_path))).get(f"/sessions/{SID}/papers").json()
    assert r["keywords_available"] is False and r["shared_keywords"] == [] and r["total"] == 2


def test_selection_check_flags_articles_without_shared_theme(tmp_path):
    write_corpus(tmp_path, [
        paper("W1", 1, ["large language models", "prompt engineering"]),
        paper("W2", 2, ["Prompt Engineering", "knowledge workers"]),
        paper("W3", 3, ["drug repurposing", "multi-agent systems"]),
        paper("W4", 4, ["graph neural networks"]),
        paper("W5", 5, []),
        paper("W6", 6),
    ])
    c = TestClient(create_app(settings(tmp_path)))
    check = lambda ids: c.get(f"/sessions/{SID}/selection-check", params={"papers": ids})  # noqa: E731
    # Deux articles sans mot-clé commun : avertissement.
    r = check("W3,W4").json()
    assert r["verdict"] == "unrelated" and r["shared"] == [] and r["checked"] == 2
    # Un article sans lien avec les autres : signalé par son titre.
    r = check("W1,W2,W3").json()
    assert r["verdict"] == "partial"
    # Session de 6 articles : trop petite pour juger un mot-clé « trop général ».
    assert r["shared"] == [{"keyword": "prompt engineering", "count": 2, "session_count": 2, "broad": False}]
    assert r["isolated"] == [{"openalex_id": "W3", "title": "Paper W3"}]
    r = check("W1,W2").json()
    assert r["verdict"] == "related" and r["isolated"] == []
    # Mots-clés inconnus (ancienne session ou liste vide) : non vérifiable, pas d'avertissement trompeur.
    r = check("W1,W5,W6").json()
    assert r["verdict"] == "unknown" and [p["openalex_id"] for p in r["unchecked"]] == ["W5", "W6"]
    assert check("W1").status_code == 422
    assert check("W1,W99").status_code == 422
    assert check("W1,../x").status_code == 422


def test_selection_check_flags_broad_keyword_and_descriptive_fiches(tmp_path):
    # Cas réel du 29/12 : 3 revues (LLM, RAG, AutoML) liées seulement par « large language models », présent dans
    # 12 des 40 articles de la session ; leurs fiches ne contiennent presque que des descriptions.
    llm = "large language models"
    papers = [paper(f"W{i}", i, [llm, f"topic {i}"] if i <= 12 else [f"other {i}"] + ["rare"] * (i in (13, 14)))
              for i in range(1, 41)]
    write_corpus(tmp_path, papers)
    for pid, kinds in {"W1": ["description", "result"], "W2": ["description"] * 3, "W3": ["description"] * 5}.items():
        # Comme les vraies fiches : un champ seul (objectif) ou une liste d'affirmations (résultats).
        fiche = {"paper_id": pid, "content": {"objective": {"kind": kinds[0], "statement": "s"},
                                              "results": [{"kind": k, "statement": "s"} for k in kinds[1:]]}}
        f = tmp_path / "fiches" / SID / "fiche-v5" / f"{pid}.json"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(fiche), encoding="utf-8")
    c = TestClient(create_app(settings(tmp_path)))
    r = c.get(f"/sessions/{SID}/selection-check", params={"papers": "W1,W2,W3"}).json()
    assert r["verdict"] == "broad" and r["session_total"] == 40
    assert r["shared"] == [{"keyword": llm, "count": 3, "session_count": 12, "broad": True}]
    assert [p["openalex_id"] for p in r["descriptive"]] == ["W2", "W3"] and r["with_fiche"] == 3
    # Un mot-clé précis (2 articles sur 40) suffit : lien jugé réel.
    r = c.get(f"/sessions/{SID}/selection-check", params={"papers": "W13,W14"}).json()
    assert r["verdict"] == "related" and r["shared"][0]["broad"] is False and r["descriptive"] == []


def test_small_selection_asks_for_fewer_broader_themes():
    from sciforecast.synthesis.fusion import THEMES_PROMPT, max_themes_for, themes_prompt

    assert max_themes_for(3) == 2 and max_themes_for(2) == 1 and max_themes_for(7) == 6
    assert max_themes_for(8) is None and max_themes_for(None) is None
    small = themes_prompt(n_papers=3)
    assert "propose 1 to 2 BROAD" in small and "Propose 5 to" not in small
    # Corpus normal (pilote) : prompt identique au caractère près.
    assert themes_prompt(n_papers=20) == themes_prompt() == THEMES_PROMPT


def test_backfill_command_fills_only_missing_keywords(tmp_path, monkeypatch):
    path = write_corpus(tmp_path, [paper("W1", 1), paper("W2", 2), paper("W3", 3, ["kept"])])
    seen = []

    def handler(req: httpx.Request):
        seen.append((req.url.path, req.url.params.get("select")))
        if req.url.path == "/works/W1":
            return httpx.Response(200, json={"id": "https://openalex.org/W1", "keywords": kw("graph neural networks")})
        return httpx.Response(404, json={"error": "not found"})

    monkeypatch.setattr(cli, "OpenAlexClient", functools.partial(
        OpenAlexClient, transport=httpx.MockTransport(handler), sleep=lambda s: None))
    monkeypatch.setattr(cli, "get_settings", lambda: settings(tmp_path))
    assert cli.main(["paper-keywords", "--session", SID]) == 1  # W2 introuvable : signalé
    papers = {p["openalex_id"]: p for p in json.loads(path.read_text(encoding="utf-8"))}
    assert papers["W1"]["keywords"] == ["graph neural networks"]
    assert "keywords" not in papers["W2"]          # redemandé au prochain essai
    assert papers["W3"]["keywords"] == ["kept"]    # déjà complet : pas redemandé
    assert seen == [("/works/W1", "id,keywords"), ("/works/W2", "id,keywords")]
    assert papers["W1"]["title"] == "Paper W1" and not path.with_suffix(".json.tmp").exists()


def test_backfill_command_rejects_bad_session(tmp_path, monkeypatch):
    monkeypatch.setattr(cli, "get_settings", lambda: settings(tmp_path))
    assert cli.main(["paper-keywords", "--session", "../x"]) == 2
