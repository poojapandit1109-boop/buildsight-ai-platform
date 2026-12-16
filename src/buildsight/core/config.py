from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    """Centralized, validated application configuration."""

    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
        validate_default=True,
    )

    app_name: str = "BuildSight AI"
    app_env: Literal["development", "testing", "production"] = "development"
    debug: bool = True

    llm_provider: Literal["mock", "openai"] = "mock"
    openai_model: str = "gpt-4.1-mini"
    openai_api_key: SecretStr | None = None

    database_url: str = "sqlite:///./buildsight.db"

    @field_validator("app_name", "openai_model", "database_url")
    @classmethod
    def validate_non_empty_strings(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Configuration value must not be empty.")
        return value

    @field_validator("database_url")
    @classmethod
    def validate_database_url(cls, value: str) -> str:
        allowed_prefixes = (
            "sqlite:///",
            "postgresql://",
            "postgresql+psycopg://",
        )
        if not value.startswith(allowed_prefixes):
            raise ValueError("Unsupported database URL scheme.")
        return value

    @model_validator(mode="after")
    def validate_provider_configuration(self):
        if self.llm_provider == "openai" and not self.openai_api_key:
            raise ValueError("OPENAI_API_KEY is required when LLM_PROVIDER is 'openai'.")

        if self.app_env == "production" and self.debug:
            raise ValueError("DEBUG must be false in production.")

        return self


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return the cached application settings instance."""
    return Settings()
