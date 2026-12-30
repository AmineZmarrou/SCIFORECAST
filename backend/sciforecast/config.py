"""Configuration centralisée (NF01, NF06). Les secrets viennent de l'environnement ou du fichier .env."""

from pathlib import Path
from typing import Literal

from pydantic import AliasChoices, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

# Racine du dépôt : backend/sciforecast/config.py -> parents[2]
REPO_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(REPO_ROOT / ".env", ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        env_ignore_empty=True,  # "OPENALEX_API_KEY=" vide = non défini
    )

    openalex_base_url: str = "https://api.openalex.org"
    openalex_api_key: SecretStr | None = None
    openalex_mailto: str | None = None
    openalex_timeout_s: float = Field(30.0, gt=0)
    openalex_max_retries: int = Field(4, ge=0, le=10)
    openalex_cache_ttl_hours: float = Field(24.0, ge=0)

    # Budget API maximal par session de collecte (NF05). 0,05 $ = environ 50 pages de 100 articles.
    max_cost_usd_per_session: float = Field(0.05, ge=0)

    # Nom préfixé pour ne pas hériter d'un DATABASE_URL global appartenant à un autre projet.
    # Ex. postgresql+psycopg://sciforecast:motdepasse@127.0.0.1:5432/sciforecast
    database_url: SecretStr | None = Field(None, validation_alias="SCIFORECAST_DATABASE_URL")

    sciforecast_data_dir: Path = REPO_ROOT / "data"

    # Serveur Qdrant (ex. http://qdrant:6333 dans Docker). Vide : mode local, fichiers dans data/qdrant
    # (un seul processus à la fois).
    qdrant_url: str | None = Field(None, validation_alias="SCIFORECAST_QDRANT_URL")

    # --- API (J6) -------------------------------------------------------------------
    # Écoute locale par défaut. Dans Docker : 0.0.0.0, avec un jeton obligatoire.
    api_host: str = Field("127.0.0.1", validation_alias="SCIFORECAST_API_HOST")
    # 8077 : le port 8000 est souvent déjà pris (autre projet Docker sur ce poste).
    api_port: int = Field(8077, ge=1, le=65535, validation_alias="SCIFORECAST_API_PORT")
    secure_cookie: bool = Field(False, validation_alias="SCIFORECAST_SECURE_COOKIE")
    api_token: SecretStr | None = Field(None, validation_alias="SCIFORECAST_API_TOKEN")

    # Courrier transactionnel réservé aux orchestrateurs.
    smtp_host: str | None = Field(None, validation_alias="SCIFORECAST_SMTP_HOST")
    smtp_port: int = Field(587, ge=1, le=65535, validation_alias="SCIFORECAST_SMTP_PORT")
    smtp_security: Literal["starttls", "ssl"] = Field("starttls", validation_alias="SCIFORECAST_SMTP_SECURITY")
    smtp_user: str | None = Field(None, validation_alias="SCIFORECAST_SMTP_USER")
    smtp_password: SecretStr | None = Field(None, validation_alias="SCIFORECAST_SMTP_PASSWORD")
    smtp_from: str | None = Field(None, validation_alias="SCIFORECAST_SMTP_FROM")

    # --- Microservices --------------------------------------------------------------
    # Jeton partagé entre l'orchestrateur et les services internes (en-tête X-Internal-Token).
    internal_token: SecretStr | None = Field(None, validation_alias="SCIFORECAST_INTERNAL_TOKEN")
    # Adresse d'un service ; vide = module appelé directement dans l'orchestrateur (monolithe).
    report_service_url: str | None = Field(None, validation_alias="SCIFORECAST_REPORT_URL")
    forecast_service_url: str | None = Field(None, validation_alias="SCIFORECAST_FORECAST_URL")
    collection_service_url: str | None = Field(None, validation_alias="SCIFORECAST_COLLECTION_URL")
    # rag-service : ingestion, recherche et embeddings ; s'il est défini, fiches et synthèse ne chargent aucun modèle.
    rag_service_url: str | None = Field(None, validation_alias="SCIFORECAST_RAG_URL")
    analysis_service_url: str | None = Field(None, validation_alias="SCIFORECAST_ANALYSIS_URL")
    synthesis_service_url: str | None = Field(None, validation_alias="SCIFORECAST_SYNTHESIS_URL")
    # Délai d'attente d'une étape longue confiée à un service (ingestion, fiches, synthèse : quotas gratuits lents).
    service_step_timeout_s: float = Field(3 * 3600, gt=0, validation_alias="SCIFORECAST_SERVICE_STEP_TIMEOUT_S")

    # --- Message broker (RabbitMQ, optionnel) ---------------------------------------
    broker_url: str | None = Field(None, validation_alias="SCIFORECAST_BROKER_URL")
    broker_user: str = Field("guest", validation_alias="SCIFORECAST_BROKER_USER")
    broker_password: str = Field("guest", validation_alias="SCIFORECAST_BROKER_PASSWORD")

    # --- LLM (API compatible OpenAI : Groq par défaut, Ollama possible) ---------
    # Ollama local : LLM_BASE_URL=http://localhost:11434/v1 et LLM_MODEL=qwen3:4b
    llm_base_url: str = "https://api.groq.com/openai/v1"
    llm_api_key: SecretStr | None = Field(None, validation_alias=AliasChoices("LLM_API_KEY", "GROQ_API_KEY"))
    llm_model: str = "openai/gpt-oss-120b"
    # Relecteur indépendant (autre famille de modèles), même fournisseur et même clé. Vide = pas de relecture.
    llm_critic_model: str | None = "qwen/qwen3.8-27b"
    llm_timeout_s: float = Field(120.0, gt=0)
    llm_max_retries: int = Field(5, ge=0, le=10)

    # --- Documents et index --------------------------------------------------------
    embedding_model: str = "BAAI/bge-small-en-v1.5"
    sparse_model: str = "Qdrant/bm25"
    download_max_mb: float = Field(25.0, gt=0)
    download_timeout_s: float = Field(60.0, gt=0)
    chunk_chars: int = Field(1200, ge=300)
    chunk_overlap_chars: int = Field(200, ge=0)


# Sujet pilote validé : IA explicable (XAI), 2017-2025.
PILOT_QUERY = '"explainable artificial intelligence" OR "explainable AI"'
PILOT_YEAR_START = 2017
PILOT_YEAR_END = 2025
PILOT_TYPES = ["article", "preprint", "review"]
PILOT_LANGUAGES = ["en"]
PILOT_BACKTEST_CUTOFFS = ["2020-12-31", "2021-12-31", "2022-12-31"]
PILOT_SESSION_ID = "20261207T192859Z-f44a6e"  # corpus pilote validé en J1
# Version de fiches validée par l'audit humain, utilisée par la synthèse (J3).
# fiche-v4 : T02 à 95 % ; fiche-v5 = v4 + passe de complétude, audit de contrôle 20/20.
REFERENCE_FICHES_VERSION = "fiche-v5"


def get_settings() -> Settings:
    return Settings()
