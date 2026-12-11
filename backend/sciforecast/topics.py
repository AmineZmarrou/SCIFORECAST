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
