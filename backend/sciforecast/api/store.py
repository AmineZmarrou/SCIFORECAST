"""Lecture des résultats sur disque (data/), avec identifiants validés contre la traversée de chemins."""

import json
import re
from pathlib import Path

from fastapi import HTTPException

SESSION_RE = re.compile(r"^\d{8}T\d{6}Z-[0-9a-f]{6}$")
PAPER_RE = re.compile(r"^W\d{1,12}$")


def check_session_id(session_id: str) -> str:
    if not SESSION_RE.match(session_id):
        raise HTTPException(422, "identifiant de session invalide (format attendu : 20261207T192859Z-f44a6e)")
    return session_id


def check_paper_id(paper_id: str) -> str:
    if not PAPER_RE.match(paper_id):
        raise HTTPException(422, "identifiant d'article invalide (format attendu : W1234567890)")
    return paper_id


def read_json(path: Path, what: str):
    if not path.is_file():
        raise HTTPException(404, f"{what} introuvable")
    return json.loads(path.read_text(encoding="utf-8"))


class Store:
    def __init__(self, data_dir: Path, fiches_version: str) -> None:
        self.data = data_dir
        self.fiches_version = fiches_version

    def corpus(self, session_id: str) -> Path:
        return self.data / "corpus" / check_session_id(session_id)

    def sessions(self) -> list[dict]:
        root = self.data / "corpus"
        out = []
        for d in sorted(root.glob("*"), reverse=True) if root.exists() else []:
            if SESSION_RE.match(d.name) and (d / "session.json").is_file():
                s = json.loads((d / "session.json").read_text(encoding="utf-8"))
                out.append({"id": s["id"], "query": s["filters"]["query"], "status": s["status"],
                            "started_at": s["started_at"], "retained": s["stats"]["retained"]})
        return out

    def session(self, session_id: str) -> dict:
        return read_json(self.corpus(session_id) / "session.json", "session")

    def papers(self, session_id: str) -> list[dict]:
        return read_json(self.corpus(session_id) / "papers.json", "articles de la session")

    def find_paper(self, paper_id: str, session_id: str | None = None) -> tuple[str, dict]:
        """Session demandée, sinon la plus récente qui a une fiche pour l'article, sinon la plus récente qui le
        contient (un même article peut figurer dans plusieurs sessions)."""
        check_paper_id(paper_id)
        ids = [check_session_id(session_id)] if session_id else [s["id"] for s in self.sessions()]
        found = []
        for sid in ids:
            p = next((p for p in self.papers(sid) if p["openalex_id"] == paper_id), None)
            if p:
                if self.fiche(sid, paper_id) is not None:
                    return sid, p
                found.append((sid, p))
        if found:
            return found[0]
        raise HTTPException(404, "article introuvable")

    def fiches_version_for(self, session_id: str) -> str:
        """Version de référence (auditée) si elle existe pour la session, sinon la version du prompt courant
        (sessions traitées depuis l'API, non auditées)."""
        from ..analysis.fiche import PROMPT_VERSION

        root = self.data / "fiches" / check_session_id(session_id)
        if (root / self.fiches_version).is_dir() or not (root / PROMPT_VERSION).is_dir():
            return self.fiches_version
        return PROMPT_VERSION

    def fiche_ids(self, session_id: str) -> set[str]:
        """Articles de la session qui ont une fiche (version utilisée pour la session)."""
        d = self.data / "fiches" / check_session_id(session_id) / self.fiches_version_for(session_id)
        return {p.stem for p in d.glob("*.json") if PAPER_RE.match(p.stem)} if d.is_dir() else set()

    def fiche(self, session_id: str, paper_id: str) -> dict | None:
        version = self.fiches_version_for(session_id)
        path = self.data / "fiches" / check_session_id(session_id) / version / f"{check_paper_id(paper_id)}.json"
        return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None

    def synthesis(self, session_id: str) -> dict:
        return read_json(self.data / "synthesis" / check_session_id(session_id) / "synthesis.json", "synthèse")

    def coverage(self, session_id: str) -> list[dict] | None:
        path = self.data / "synthesis" / check_session_id(session_id) / "coverage.json"
        return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None

    def trends_dir(self, session_id: str | None) -> Path:
        """Tendances propres à la session (étape « tendances » de l'API) si elles existent, sinon celles du
        pilote (data/trends)."""
        if session_id:
            own = self.data / "trends" / check_session_id(session_id)
            if (own / "trends.json").is_file():
                return own
        return self.data / "trends"

    def trends(self, session_id: str | None = None) -> dict:
        from ..trends.presentation import published_trends

        return published_trends(read_json(self.trends_dir(session_id) / "trends.json",
                                          "prévision (onglet « Traitements », étape « Tendances »)"))

    def keywords(self, session_id: str | None = None) -> dict | None:
        path = self.trends_dir(session_id) / "keywords.json"
        return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None

    def trend_profile(self, session_id: str | None = None) -> dict:
        from ..topics import XAI

        path = self.trends_dir(session_id) / "profile.json"
        return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else XAI.model_dump()
