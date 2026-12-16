from fastapi.testclient import TestClient

from buildsight.api.app import APP_VERSION, create_app
from buildsight.api.main import app
from buildsight.core.config import Settings


def test_health_endpoint_returns_expected_response():
    client = TestClient(app)

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "service": "BuildSight AI",
        "version": APP_VERSION,
    }


def test_application_metadata():
    assert app.title == "BuildSight AI"
    assert app.version == APP_VERSION
    assert app.state.settings.llm_provider == "mock"


def test_custom_settings_are_injected_into_application():
    settings = Settings(
        _env_file=None,
        app_name="BuildSight Test API",
        app_env="testing",
        debug=False,
        llm_provider="mock",
    )

    test_app = create_app(settings)

    assert test_app.title == "BuildSight Test API"
    assert test_app.debug is False
    assert test_app.state.settings is settings


def test_health_endpoint_uses_custom_application_metadata():
    settings = Settings(
        _env_file=None,
        app_name="BuildSight Test API",
        app_env="testing",
        debug=False,
        llm_provider="mock",
    )

    client = TestClient(create_app(settings))
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "service": "BuildSight Test API",
        "version": APP_VERSION,
    }


def test_openapi_contains_health_endpoint():
    schema = app.openapi()

    assert schema["info"]["title"] == "BuildSight AI"
    assert schema["info"]["version"] == APP_VERSION
    assert "/health" in schema["paths"]
    assert "get" in schema["paths"]["/health"]


def test_unknown_endpoint_returns_404():
    client = TestClient(app)

    response = client.get("/does-not-exist")

    assert response.status_code == 404
