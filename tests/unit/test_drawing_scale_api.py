from uuid import uuid4

from fastapi.testclient import TestClient

from buildsight.api.app import create_app
from buildsight.api.routes import drawings, inspection
from buildsight.ingestion import drawing_inspector
from buildsight.ingestion.drawing_inspector import DrawingNotFoundError
from buildsight.ingestion.drawing_scale_detector import (
    DrawingScaleDetectionError,
)
from buildsight.ingestion.schemas import (
    DrawingScale,
    DrawingScaleDetectionResponse,
)


def create_client(tmp_path, monkeypatch):
    """Create an API client with an isolated upload directory."""

    monkeypatch.setattr(drawings, "UPLOAD_DIRECTORY", tmp_path)
    monkeypatch.setattr(drawing_inspector, "UPLOAD_DIRECTORY", tmp_path)

    return TestClient(create_app())


def test_drawing_scale_api_returns_detected_scales(
    tmp_path,
    monkeypatch,
):
    """Return normalized scale annotations for an uploaded drawing."""

    client = create_client(tmp_path, monkeypatch)
    file_id = uuid4()

    expected_response = DrawingScaleDetectionResponse(
        file_id=file_id,
        filename="floor-plan.png",
        page_count=2,
        scales=[
            DrawingScale(
                page_number=1,
                raw_text="SCALE 1:100",
                numerator=1,
                denominator=100,
            ),
            DrawingScale(
                page_number=2,
                raw_text="1:50",
                numerator=1,
                denominator=50,
            ),
        ],
        scale_count=2,
    )

    monkeypatch.setattr(
        inspection,
        "detect_drawing_scales",
        lambda _: expected_response,
    )

    response = client.get(f"/drawings/{file_id}/scale")

    assert response.status_code == 200

    data = response.json()

    assert data["file_id"] == str(file_id)
    assert data["filename"] == "floor-plan.png"
    assert data["page_count"] == 2
    assert data["scale_count"] == 2
    assert data["scales"][0]["numerator"] == 1
    assert data["scales"][0]["denominator"] == 100
    assert data["scales"][1]["denominator"] == 50


def test_drawing_scale_api_returns_404_for_missing_file(
    tmp_path,
    monkeypatch,
):
    """Return 404 when the uploaded drawing does not exist."""

    client = create_client(tmp_path, monkeypatch)

    def raise_not_found(_):
        raise DrawingNotFoundError("Uploaded drawing does not exist.")

    monkeypatch.setattr(
        inspection,
        "detect_drawing_scales",
        raise_not_found,
    )

    response = client.get(f"/drawings/{uuid4()}/scale")

    assert response.status_code == 404


def test_drawing_scale_api_returns_422_for_detection_failure(
    tmp_path,
    monkeypatch,
):
    """Return standardized 422 when scale detection fails."""

    client = create_client(tmp_path, monkeypatch)

    def raise_detection_error(_):
        raise DrawingScaleDetectionError("Drawing scale detection failed.")

    monkeypatch.setattr(
        inspection,
        "detect_drawing_scales",
        raise_detection_error,
    )

    response = client.get(f"/drawings/{uuid4()}/scale")

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "http_422"
    assert response.json()["error"]["message"] == "Request failed"
    assert response.json()["request_id"]


def test_drawing_scale_api_returns_422_for_invalid_uuid(
    tmp_path,
    monkeypatch,
):
    """Reject malformed drawing identifiers."""

    client = create_client(tmp_path, monkeypatch)

    response = client.get("/drawings/not-a-valid-uuid/scale")

    assert response.status_code == 422
