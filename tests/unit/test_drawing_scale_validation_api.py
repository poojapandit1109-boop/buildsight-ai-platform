from uuid import uuid4

from fastapi.testclient import TestClient

from buildsight.api.app import create_app
from buildsight.api.routes import drawings, inspection
from buildsight.ingestion import drawing_inspector
from buildsight.ingestion.drawing_inspector import DrawingNotFoundError
from buildsight.ingestion.drawing_scale_validator import (
    DrawingScaleValidationError,
)
from buildsight.ingestion.schemas import (
    DrawingScale,
    DrawingScalePageValidation,
    DrawingScaleValidationResponse,
)


def create_client(tmp_path, monkeypatch):
    """Create an API client with an isolated upload directory."""

    monkeypatch.setattr(drawings, "UPLOAD_DIRECTORY", tmp_path)
    monkeypatch.setattr(drawing_inspector, "UPLOAD_DIRECTORY", tmp_path)

    return TestClient(create_app())


def test_drawing_scale_validation_api_returns_page_validation(
    tmp_path,
    monkeypatch,
):
    """Return page-level scale validation results."""

    client = create_client(tmp_path, monkeypatch)
    file_id = uuid4()

    expected_response = DrawingScaleValidationResponse(
        file_id=file_id,
        filename="floor-plan.png",
        page_count=3,
        pages=[
            DrawingScalePageValidation(
                page_number=1,
                status="single_scale",
                detected_scale_count=1,
                scales=[
                    DrawingScale(
                        page_number=1,
                        raw_text="1:100",
                        numerator=1,
                        denominator=100,
                    )
                ],
                requires_manual_review=False,
            ),
            DrawingScalePageValidation(
                page_number=2,
                status="not_detected",
                detected_scale_count=0,
                scales=[],
                requires_manual_review=False,
            ),
            DrawingScalePageValidation(
                page_number=3,
                status="multiple_scales",
                detected_scale_count=2,
                scales=[
                    DrawingScale(
                        page_number=3,
                        raw_text="1:50",
                        numerator=1,
                        denominator=50,
                    ),
                    DrawingScale(
                        page_number=3,
                        raw_text="1:200",
                        numerator=1,
                        denominator=200,
                    ),
                ],
                requires_manual_review=True,
            ),
        ],
        pages_without_scale=1,
        pages_with_multiple_scales=1,
        requires_manual_review=True,
    )

    monkeypatch.setattr(
        inspection,
        "validate_drawing_scales",
        lambda _: expected_response,
    )

    response = client.get(f"/drawings/{file_id}/scale/validate")

    assert response.status_code == 200

    data = response.json()

    assert data["file_id"] == str(file_id)
    assert data["filename"] == "floor-plan.png"
    assert data["page_count"] == 3
    assert data["pages_without_scale"] == 1
    assert data["pages_with_multiple_scales"] == 1
    assert data["requires_manual_review"] is True

    assert data["pages"][0]["status"] == "single_scale"
    assert data["pages"][1]["status"] == "not_detected"
    assert data["pages"][2]["status"] == "multiple_scales"


def test_drawing_scale_validation_api_returns_404_for_missing_file(
    tmp_path,
    monkeypatch,
):
    """Return 404 when the uploaded drawing does not exist."""

    client = create_client(tmp_path, monkeypatch)

    def raise_not_found(_):
        raise DrawingNotFoundError("Uploaded drawing does not exist.")

    monkeypatch.setattr(
        inspection,
        "validate_drawing_scales",
        raise_not_found,
    )

    response = client.get(f"/drawings/{uuid4()}/scale/validate")

    assert response.status_code == 404


def test_drawing_scale_validation_api_returns_422_for_validation_failure(
    tmp_path,
    monkeypatch,
):
    """Return standardized 422 when scale validation fails."""

    client = create_client(tmp_path, monkeypatch)

    def raise_validation_error(_):
        raise DrawingScaleValidationError("Drawing scale validation failed.")

    monkeypatch.setattr(
        inspection,
        "validate_drawing_scales",
        raise_validation_error,
    )

    response = client.get(f"/drawings/{uuid4()}/scale/validate")

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "http_422"
    assert response.json()["error"]["message"] == "Request failed"
    assert response.json()["request_id"]


def test_drawing_scale_validation_api_returns_422_for_invalid_uuid(
    tmp_path,
    monkeypatch,
):
    """Reject malformed drawing identifiers."""

    client = create_client(tmp_path, monkeypatch)

    response = client.get("/drawings/not-a-valid-uuid/scale/validate")

    assert response.status_code == 422
