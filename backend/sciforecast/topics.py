"""Profils de sujet : tout ce qui, dans la chaîne, dépend du domaine étudié.

Le pilote (XAI) est le profil par défaut ; ses valeurs reproduisent exactement celles qui étaient écrites
en dur avant J6 (requêtes, prompts, exclusions), pour que les résultats audités restent valables.

Un profil est validé à l'entrée (NF01) : la requête suit les mêmes règles que SearchFilters, et la
sous-discipline de référence est un identifiant OpenAlex numérique.
"""

import json
import re
from pathlib import Path

from pydantic import BaseModel, Field, field_validator

_SUBFIELD = re.compile(r"^\d{3,5}$")
_TOPIC = re.compile(r"^T\d+$")


class TopicProfile(BaseModel):
    slug: str = Field(pattern=r"^[a-z0-9][a-z0-9\-]{1,40}$")
    query: str = Field(min_length=2, max_length=500)
    domain_en: str = Field(min_length=2, max_length=80)      # pour les prompts : « explainable AI (XAI) »
    domain_fr: str = Field(min_length=2, max_length=80)      # pour les rapports : « IA explicable (XAI) »
    reference_subfield: str = Field(description="sous-discipline OpenAlex qui sert de dénominateur aux parts")
    reference_label: str = "Artificial Intelligence"
    excluded_keywords: list[str] = Field(default_factory=list)  # mots-clés OpenAlex qui reformulent la requête
    excluded_topics: list[str] = Field(default_factory=list)    # sujets OpenAlex identiques au sujet étudié
    theme_examples: str = ""                                   # exemples de thèmes donnés au LLM

    @field_validator("query")
    @classmethod
    def _query_safe(cls, v: str) -> str:
        v = v.strip()
        if any(c in v for c in ",|\n\r"):
            raise ValueError("la requête ne doit contenir ni virgule, ni '|', ni retour à la ligne")
        return v

    @field_validator("reference_subfield")
    @classmethod
    def _subfield(cls, v: str) -> str:
        if not _SUBFIELD.match(v):
            raise ValueError("identifiant de sous-discipline OpenAlex numérique attendu (ex. 1702)")
        return v

    @field_validator("excluded_topics")
    @classmethod
    def _topics(cls, v: list[str]) -> list[str]:
        bad = [t for t in v if not _TOPIC.match(t)]
        if bad:
            raise ValueError(f"identifiants de sujet OpenAlex attendus (ex. T12026) : {bad}")
        return v


XAI = TopicProfile(
    slug="xai",
    query='"explainable artificial intelligence" OR "explainable AI"',
    domain_en="explainable AI (XAI)",
    domain_fr="IA explicable (XAI)",
    reference_subfield="1702",
    reference_label="Artificial Intelligence",
    excluded_keywords=["explainable-ai", "explainable-artificial-intelligence", "xai", "artificial-intelligence"],
    excluded_topics=["T12026"],
    # Retour à la ligne conservé : le prompt du pilote doit rester identique à celui des runs audités.
    theme_examples='"Is there an\naccuracy-interpretability trade-off?", "How can explanations be evaluated?"',
)

BUILTIN = {XAI.slug: XAI}

_PHRASE_RE = re.compile(r'"([^"]+)"|([^\s"()]+)')
_OPERATORS = {"and", "or", "not"}


def query_terms(query: str) -> list[str]:
    """Expressions et mots d'une requête booléenne OpenAlex, sans les opérateurs."""
    out = []
    for quoted, word in _PHRASE_RE.findall(query):
        term = (quoted or word).strip().lower()
        if term and term not in _OPERATORS and len(term) >= 3:
            out.append(term)
    return list(dict.fromkeys(out))


def _slug(term: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", term.lower()).strip("-")


def infer_profile(client, session: dict, today=None) -> TopicProfile:
    """Profil d'une session lancée depuis l'API, déduit d'OpenAlex (déterministe, sans LLM) :
    - discipline de référence : sous-discipline la plus fréquente parmi les travaux de la requête sur une
      fenêtre historique représentative (au moins 5 années complètes : une seule année incomplète comme 2026
      peut biaiser la référence vers un domaine émergent) ;
    - mots-clés exclus : ceux qui reformulent la requête (mêmes termes) ;
    - sujets exclus : sujets OpenAlex dont le nom contient un terme de la requête.
    Ces choix sont enregistrés avec le profil et rapportés dans les tendances."""
    from datetime import date

    from .models import session_expression
    from .trends.series import BASE_FILTER

    f = session["filters"]
    today = today or date.today()
    last_complete = today.year - 1
    y_start, y_end = f["year_start"], f["year_end"]
    if y_end - y_start < 4 or y_end >= today.year:
        y_start, y_end = last_complete - 9, last_complete
    query = session_expression(f)  # mêmes résultats que la collecte, mots-clés compris
    base = f"title_and_abstract.search:{query},{BASE_FILTER},publication_year:{y_start}-{y_end}"
    sub = client._get("/works", {"filter": base, "group_by": "primary_topic.subfield.id"}).get("group_by") or []
    sub = [g for g in sub if str(g.get("key") or "").rstrip("/").rsplit("/", 1)[-1].isdigit()]
    if not sub:
        raise ValueError("aucune sous-discipline trouvée pour cette requête : tendances impossibles")
    top = max(sub, key=lambda g: int(g["count"]))
    topics = client._get("/works", {"filter": base, "group_by": "primary_topic.id"}).get("group_by") or []
    terms = query_terms(query)
    excluded_topics = [str(g["key"]).rstrip("/").rsplit("/", 1)[-1] for g in topics
                       if any(t in str(g.get("key_display_name") or "").lower() for t in terms)]
    domain = re.sub(r"\s+", " ", f["query"].replace('"', "")).strip()[:80]
    return TopicProfile(
        slug="s-" + session["id"].lower(), query=query, domain_en=domain if len(domain) >= 2 else "the topic",
        domain_fr=domain if len(domain) >= 2 else "le sujet",
        reference_subfield=str(top["key"]).rstrip("/").rsplit("/", 1)[-1],
        reference_label=str(top.get("key_display_name") or "sous-discipline de référence")[:80],
        excluded_keywords=[_slug(t) for t in terms],
        excluded_topics=[t for t in excluded_topics if _TOPIC.match(t)])


def load_profile(name_or_path: str | None) -> TopicProfile:
    """Profil intégré (« xai ») ou fichier JSON. Sans argument : le pilote."""
    if not name_or_path:
        return XAI
    if name_or_path in BUILTIN:
        return BUILTIN[name_or_path]
    path = Path(name_or_path)
    if not path.exists():
        raise ValueError(f"profil inconnu : {name_or_path} (intégrés : {sorted(BUILTIN)}, ou chemin d'un JSON)")
    return TopicProfile.model_validate(json.loads(path.read_text(encoding="utf-8")))
