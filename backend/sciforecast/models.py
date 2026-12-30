"""Modèles de données du jalon J1 : paramètres de recherche, articles, session de collecte."""

from datetime import datetime
from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

ALLOWED_TYPES = {
    "article", "preprint", "review", "book-chapter", "book",
    "dissertation", "dataset", "report", "letter", "editorial",
}


class AccessStatus(str, Enum):
    """Disponibilité réelle du contenu (F03). Ne jamais confondre résumé et texte intégral."""

    FULL_TEXT = "full_text"              # version ouverte légitime signalée par la source
    ABSTRACT_ONLY = "abstract_only"      # résumé public seulement
    METADATA_ONLY = "metadata_only"      # ni texte ouvert ni résumé : exclu de l'analyse de contenu
    RETRIEVAL_FAILED = "retrieval_failed"  # réservé au téléchargement (J2)


PAPER_ID_PATTERN = r"^W\d{1,12}$"
MAX_SELECTION = 20  # articles d'une synthèse : au plus 20 fiches par traitement (quotas gratuits du LLM)


def search_expression(query: str, keywords: list[str] | None = None) -> str:
    """Expression envoyée à OpenAlex : le sujet, et au moins un des mots-clés s'il y en a."""
    if not keywords:
        return query
    return f"({query}) AND (" + " OR ".join(f'"{k}"' for k in keywords) + ")"


def session_expression(filters: dict) -> str:
    """Même expression, à partir des filtres enregistrés d'une session (avec ou sans mots-clés)."""
    return search_expression(filters["query"], filters.get("keywords"))


class SearchFilters(BaseModel):
    """Paramètres d'une recherche (F01). Validés à la frontière d'entrée. Les champs `access` et `content` des
    anciennes sessions sont ignorés."""

    query: str = Field(min_length=2, max_length=500)  # sujet de recherche
    keywords: list[str] = Field(default_factory=list, max_length=8)  # au moins un doit apparaître
    year_start: int = Field(ge=1900, le=2100)
    year_end: int = Field(ge=1900, le=2100)
    types: list[str] = Field(default_factory=lambda: ["article", "preprint", "review"])
    languages: list[str] = Field(default_factory=lambda: ["en"])
    min_citations: int | None = Field(default=None, ge=0)  # au moins 1 dans tous les cas
    max_results: int = Field(default=100, ge=1, le=2000)  # articles VALIDES demandés

    @property
    def required_citations(self) -> int:
        return max(1, self.min_citations or 0)

    @property
    def expression(self) -> str:
        return search_expression(self.query, self.keywords)

    @field_validator("keywords")
    @classmethod
    def _keywords_safe(cls, v: list[str]) -> list[str]:
        out = []
        for k in v:
            k = " ".join(k.split())
            if any(c in k for c in ',|"()'):
                raise ValueError("un mot-clé ne doit contenir ni virgule, ni '|', ni guillemet, ni parenthèse")
            if len(k) > 80:
                raise ValueError("un mot-clé est limité à 80 caractères")
            if k:
                out.append(k)
        return list(dict.fromkeys(out))

    @field_validator("query")
    @classmethod
    def _query_safe(cls, v: str) -> str:
        v = v.strip()
        # La virgule et la barre verticale sont des séparateurs dans la syntaxe de filtre OpenAlex.
        if any(c in v for c in ",|\n\r"):
            raise ValueError("la requête ne doit contenir ni virgule, ni '|', ni retour à la ligne")
        return v

    @field_validator("types")
    @classmethod
    def _types_known(cls, v: list[str]) -> list[str]:
        unknown = set(v) - ALLOWED_TYPES
        if unknown:
            raise ValueError(f"types inconnus : {sorted(unknown)}")
        return v

    @field_validator("languages")
    @classmethod
    def _languages_iso(cls, v: list[str]) -> list[str]:
        for lang in v:
            if len(lang) != 2 or not lang.isalpha():
                raise ValueError(f"code langue ISO 639-1 attendu, reçu : {lang!r}")
        return [lang.lower() for lang in v]

    @model_validator(mode="after")
    def _years_ordered(self) -> "SearchFilters":
        if self.year_start > self.year_end:
            raise ValueError("year_start doit être inférieur ou égal à year_end")
        if len(self.expression) > 500:
            raise ValueError("requête et mots-clés trop longs (500 caractères au total)")
        return self


class Paper(BaseModel):
    """Article normalisé avec provenance (F03, F04)."""

    openalex_id: str
    doi: str | None = None
    title: str
    publication_year: int
    publication_date: str | None = None
    type: str | None = None
    language: str | None = None
    venue: str | None = None
    authors: list[str] = Field(default_factory=list)
    cited_by_count: int = 0
    abstract: str | None = None
    # Mots-clés attribués par OpenAlex à l'article (à ne pas confondre avec les mots-clés de la recherche).
    keywords: list[str] = Field(default_factory=list)

    access_status: AccessStatus
    oa_status: str | None = None
    oa_url: str | None = None
    pdf_url: str | None = None
    oa_pdf_urls: list[str] = Field(default_factory=list)  # toutes les copies PDF ouvertes connues
    license: str | None = None
    version: str | None = None
    landing_page_url: str | None = None
    is_retracted: bool = False
    is_pulled: bool = False  # rétracté, retiré ou supprimé selon OpenAlex
    pull_notices: list[str] = Field(default_factory=list)  # "retraction:W123", etc.
    is_preprint: bool = False

    source: Literal["openalex"] = "openalex"
    source_ids: dict[str, str] = Field(default_factory=dict)
    related_versions: list[str] = Field(default_factory=list)  # prépublication <-> version publiée
    rank: int  # rang dans la session : citations décroissantes (version 1 : pertinence OpenAlex)
    retrieved_at: datetime


class DuplicateRecord(BaseModel):
    removed_id: str
    kept_id: str
    reason: Literal["doi", "openalex_id", "title_author_year", "preprint_of_published"]


class ExclusionRecord(BaseModel):
    openalex_id: str | None
    reason: str


class CollectionStats(BaseModel):
    raw_records: int = 0
    retained: int = 0
    duplicates: int = 0
    excluded: int = 0
    pages_fetched: int = 0
    cache_hits: int = 0
    source_total_count: int | None = None
    by_access_status: dict[str, int] = Field(default_factory=dict)
    # Règles version 2 : détail des exclusions et raison de l'arrêt.
    target: int = 0
    no_abstract: int = 0
    no_citation: int = 0
    off_topic: int = 0
    stop_reason: Literal["target_reached", "exhausted", "budget", "cancelled", "error"] | None = None


class ResearchSession(BaseModel):
    """Trace complète et reproductible d'une collecte (F01, F05, NF07)."""

    id: str
    filters: SearchFilters
    source: Literal["openalex"] = "openalex"
    # 1 : anciennes sessions (filtre d'accès, ordre de pertinence) ; 2 : résumé et citations obligatoires,
    # classement par citations, analyse sur les résumés.
    rules_version: int = 1
    request_filter: str  # filtre exact envoyé à OpenAlex (sans clé API)
    request_params: dict[str, str] = Field(default_factory=dict)  # autres paramètres de requête
    started_at: datetime
    finished_at: datetime | None = None
    status: Literal["running", "completed", "partial", "failed"] = "running"
    partial: bool = False
    errors: list[str] = Field(default_factory=list)
    cost_usd: float = 0.0
    stats: CollectionStats = Field(default_factory=CollectionStats)
