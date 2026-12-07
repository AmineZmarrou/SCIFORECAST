"""Configuration centralisée (NF01, NF06). Les secrets viennent de l'environnement ou du fichier .env."""

from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

# Racine du dépôt : backend/sciforecast/config.py -> parents[2]
REPO_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(REPO_ROOT / ".env", ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    openalex_base_url: str = "https://api.openalex.org"
    openalex_api_key: SecretStr | None = None
    openalex_mailto: str | None = None
    openalex_timeout_s: float = Field(30.0, gt=0)
    openalex_max_retries: int = Field(4, ge=0, le=10)
    openalex_cache_ttl_hours: float = Field(24.0, ge=0)

    sciforecast_data_dir: Path = REPO_ROOT / "data"


# Sujet pilote validé : IA explicable (XAI), 2017-2025.
PILOT_QUERY = '"explainable artificial intelligence" OR "explainable AI"'
PILOT_YEAR_START = 2017
PILOT_YEAR_END = 2025
PILOT_TYPES = ["article", "preprint", "review"]
PILOT_LANGUAGES = ["en"]
PILOT_BACKTEST_CUTOFFS = ["2020-12-31", "2021-12-31", "2022-12-31"]


def get_settings() -> Settings:
    return Settings()
