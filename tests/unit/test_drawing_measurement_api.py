from fastapi.testclient import TestClient

from buildsight.api.app import create_app
from buildsight.api.routes import drawings, inspection
from buildsight.ingestion.drawing_measurement import DrawingMeasurementError
from buildsight.ingestion.schemas import (
    DrawingMeasurementRequest,
    DrawingMeasurementResponse,
)


def create_client(tmp_path, monkeypatch):
    """Create an API client with an isolated upload directory."""

    monkeypatch.setattr(drawings, "UPLOAD_DIRECTORY", tmp_path)

    return TestClient(create_app())


def test_drawing_measurement_api_calculates_real_world_measurement(
    tmp_path,
    monkeypatch,
):
    """Return a scale-aware measurement for a valid request."""

    client = create_client(tmp_path, monkeypatch)

    response = client.post(
        "/drawings/measure",
        json={
            "paper_value": 20,
            "paper_unit": "mm",
            "scale_numerator": 1,
            "scale_denominator": 100,
            "output_unit": "m",
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["paper_value"] == 20
    assert data["paper_unit"] == "mm"
    assert data["scale_numerator"] == 1
    assert data["scale_denominator"] == 100
    assert data["real_world_value"] == 2
    assert data["output_unit"] == "m"
    assert data["real_world_value_mm"] == 2000


def test_drawing_measurement_api_returns_422_for_invalid_request(
    tmp_path,
    monkeypatch,
):
    """Reject invalid measurement values."""

    client = create_client(tmp_path, monkeypatch)

    response = client.post(
        "/drawings/measure",
        json={
            "paper_value": 0,
            "paper_unit": "mm",
            "scale_numerator": 1,
            "scale_denominator": 100,
            "output_unit": "mm",
        },
    )

    assert response.status_code == 422


def test_drawing_measurement_api_rejects_unexpected_fields(
    tmp_path,
    monkeypatch,
):
    """Reject unexpected request fields."""

    client = create_client(tmp_path, monkeypatch)

    response = client.post(
        "/drawings/measure",
        json={
            "paper_value": 20,
            "paper_unit": "mm",
            "scale_numerator": 1,
            "scale_denominator": 100,
            "output_unit": "mm",
            "unexpected_field": True,
        },
    )

    assert response.status_code == 422


def test_drawing_measurement_api_maps_service_errors_to_422(
    tmp_path,
    monkeypatch,
):
    """Map measurement calculation failures to HTTP 422."""

    client = create_client(tmp_path, monkeypatch)

    def raise_measurement_error(
        request: DrawingMeasurementRequest,
    ) -> DrawingMeasurementResponse:
        raise DrawingMeasurementError("Measurement calculation failed.")

    monkeypatch.setattr(
        inspection,
        "calculate_drawing_measurement",
        raise_measurement_error,
    )

    response = client.post(
        "/drawings/measure",
        json={
            "paper_value": 20,
            "paper_unit": "mm",
            "scale_numerator": 1,
            "scale_denominator": 100,
            "output_unit": "mm",
        },
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "http_422"
    assert response.json()["error"]["message"] == "Request failed"
    assert response.json()["request_id"]
