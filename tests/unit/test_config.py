import pytest
from pydantic import SecretStr, ValidationError

from buildsight.core.config import Settings, get_settings


@pytest.fixture(autouse=True)
def clean_settings_environment(monkeypatch):
    """Prevent machine-level environment variables affecting tests."""
    for name in (
        "APP_NAME",
        "APP_ENV",
        "DEBUG",
        "LLM_PROVIDER",
        "OPENAI_MODEL",
        "OPENAI_API_KEY",
        "DATABASE_URL",
    ):
        monkeypatch.delenv(name, raising=False)

    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def test_default_settings():
    settings = Settings(_env_file=None)

    assert settings.app_name == "BuildSight AI"
    assert settings.app_env == "development"
    assert settings.debug is True
    assert settings.llm_provider == "mock"
    assert settings.database_url == "sqlite:///./buildsight.db"
    assert settings.openai_api_key is None


def test_settings_can_load_dotenv_file(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text(
        "APP_NAME=BuildSight Test\nAPP_ENV=testing\nDEBUG=false\nLLM_PROVIDER=mock\n",
        encoding="utf-8",
    )

    settings = Settings(_env_file=env_file)

    assert settings.app_name == "BuildSight Test"
    assert settings.app_env == "testing"
    assert settings.debug is False
    assert settings.llm_provider == "mock"


def test_environment_variables_override_dotenv(monkeypatch, tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text("APP_NAME=From dotenv\n", encoding="utf-8")

    monkeypatch.setenv("APP_NAME", "From environment")

    settings = Settings(_env_file=env_file)

    assert settings.app_name == "From environment"


def test_openai_provider_requires_api_key():
    with pytest.raises(ValidationError, match="OPENAI_API_KEY"):
        Settings(_env_file=None, llm_provider="openai")


def test_openai_provider_accepts_api_key():
    settings = Settings(
        _env_file=None,
        llm_provider="openai",
        openai_api_key="test-key",
    )

    assert settings.llm_provider == "openai"
    assert isinstance(settings.openai_api_key, SecretStr)
    assert settings.openai_api_key.get_secret_value() == "test-key"
    assert "test-key" not in str(settings.openai_api_key)


def test_production_rejects_debug_mode():
    with pytest.raises(ValidationError, match="DEBUG must be false"):
        Settings(
            _env_file=None,
            app_env="production",
            debug=True,
        )


def test_production_accepts_debug_disabled():
    settings = Settings(
        _env_file=None,
        app_env="production",
        debug=False,
    )

    assert settings.app_env == "production"
    assert settings.debug is False


def test_invalid_llm_provider_is_rejected():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, llm_provider="unsupported")


def test_unsupported_database_scheme_is_rejected():
    with pytest.raises(ValidationError, match="Unsupported database URL"):
        Settings(
            _env_file=None,
            database_url="mysql://localhost/buildsight",
        )


def test_empty_app_name_is_rejected():
    with pytest.raises(ValidationError, match="must not be empty"):
        Settings(_env_file=None, app_name="   ")


def test_settings_are_cached():
    first = get_settings()
    second = get_settings()

    assert first is second
