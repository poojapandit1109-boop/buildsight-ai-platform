from uuid import UUID

from fastapi.testclient import TestClient

from buildsight.api.app import create_app
from buildsight.core.config import Settings


def create_test_app():
    settings = Settings(
        _env_file=None,
        app_env="testing",
        debug=False,
        llm_provider="mock",
    )
    return create_app(settings)


def test_health_response_contains_generated_request_id():
    client = TestClient(create_test_app())

    response = client.get("/health")

    assert response.status_code == 200
    assert response.headers["X-Request-ID"] == response.json().get(
        "request_id",
        response.headers["X-Request-ID"],
    )
    UUID(response.headers["X-Request-ID"])


def test_valid_incoming_request_id_is_preserved():
    client = TestClient(create_test_app())
    request_id = "12345678-1234-5678-1234-567812345678"

    response = client.get(
        "/health",
        headers={"X-Request-ID": request_id},
    )

    assert response.status_code == 200
    assert response.headers["X-Request-ID"] == request_id


def test_invalid_incoming_request_id_is_replaced():
    client = TestClient(create_test_app())

    response = client.get(
        "/health",
        headers={"X-Request-ID": "not-a-valid-uuid"},
    )

    assert response.status_code == 200
    assert response.headers["X-Request-ID"] != "not-a-valid-uuid"
    UUID(response.headers["X-Request-ID"])


def test_not_found_uses_standard_error_response():
    client = TestClient(create_test_app())
    request_id = "12345678-1234-5678-1234-567812345678"

    response = client.get(
        "/does-not-exist",
        headers={"X-Request-ID": request_id},
    )

    assert response.status_code == 404

    body = response.json()

    assert body["error"]["code"] == "http_404"
    assert body["error"]["message"] == "Resource not found"
    assert body["request_id"] == request_id
    assert response.headers["X-Request-ID"] == request_id


def test_validation_error_uses_standard_error_response():
    client = TestClient(create_test_app())
    request_id = "12345678-1234-5678-1234-567812345678"

    response = client.post(
        "/tasks",
        headers={"X-Request-ID": request_id},
        json={
            "title": "x",
            "task_type": "invalid_type",
            "unexpected": "sensitive-input",
        },
    )

    assert response.status_code == 422

    body = response.json()

    assert body["error"]["code"] == "validation_error"
    assert body["error"]["message"] == "Request validation failed"
    assert body["request_id"] == request_id
    assert body["error"]["details"]
    assert "sensitive-input" not in response.text
    assert "input" not in body["error"]["details"][0]


def test_unexpected_exception_returns_safe_error_response():
    application = create_test_app()

    async def raise_test_exception():
        raise RuntimeError("internal-secret-error")

    application.add_api_route(
        "/test-internal-error",
        raise_test_exception,
        methods=["GET"],
    )

    client = TestClient(
        application,
        raise_server_exceptions=False,
    )

    request_id = "12345678-1234-5678-1234-567812345678"

    response = client.get(
        "/test-internal-error",
        headers={"X-Request-ID": request_id},
    )

    assert response.status_code == 500

    body = response.json()

    assert body["error"]["code"] == "internal_server_error"
    assert body["error"]["message"] == "An unexpected error occurred."
    assert body["request_id"] == request_id
    assert "internal-secret-error" not in response.text
    assert response.headers["X-Request-ID"] == request_id


def test_task_submission_still_returns_accepted_response():
    client = TestClient(create_test_app())

    response = client.post(
        "/tasks",
        json={
            "title": "Analyze architectural drawing",
            "task_type": "drawing_analysis",
        },
    )

    assert response.status_code == 202
    assert response.json()["status"] == "received"
    UUID(response.json()["task_id"])
    UUID(response.headers["X-Request-ID"])
