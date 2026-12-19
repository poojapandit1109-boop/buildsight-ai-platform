from uuid import uuid4

from fastapi.testclient import TestClient

from buildsight.api.app import create_app
from buildsight.api.routes import drawings, inspection
from buildsight.ingestion import drawing_inspector
from buildsight.ingestion.drawing_dimension_extractor import (
    DrawingDimensionExtractionError,
)
from buildsight.ingestion.drawing_inspector import DrawingNotFoundError
from buildsight.ingestion.schemas import (
    DrawingDimension,
    DrawingDimensionExtractionResponse,
)


def create_client(tmp_path, monkeypatch):
    """Create an API client with an isolated upload directory."""

    monkeypatch.setattr(drawings, "UPLOAD_DIRECTORY", tmp_path)
    monkeypatch.setattr(drawing_inspector, "UPLOAD_DIRECTORY", tmp_path)

    return TestClient(create_app())


def test_drawing_dimension_api_returns_extracted_dimensions(
    tmp_path,
    monkeypatch,
):
    """Return normalized dimensions for an uploaded drawing."""

    client = create_client(tmp_path, monkeypatch)
    file_id = uuid4()

    expected_response = DrawingDimensionExtractionResponse(
        file_id=file_id,
        filename="floor-plan.png",
        page_count=2,
        dimensions=[
            DrawingDimension(
                page_number=1,
                raw_text="5000 mm",
                value=5000.0,
                unit="mm",
                value_mm=5000.0,
                dimension_type="linear",
            ),
            DrawingDimension(
                page_number=2,
                raw_text="3.5 m",
                value=3.5,
                unit="m",
                value_mm=3500.0,
                dimension_type="linear",
            ),
        ],
        dimension_count=2,
    )

    monkeypatch.setattr(
        inspection,
        "extract_drawing_dimensions",
        lambda _: expected_response,
    )

    response = client.get(f"/drawings/{file_id}/dimensions")

    assert response.status_code == 200

    data = response.json()

    assert data["file_id"] == str(file_id)
    assert data["filename"] == "floor-plan.png"
    assert data["page_count"] == 2
    assert data["dimension_count"] == 2
    assert data["dimensions"][0]["value_mm"] == 5000.0
    assert data["dimensions"][1]["value_mm"] == 3500.0


def test_drawing_dimension_api_returns_404_for_missing_file(
    tmp_path,
    monkeypatch,
):
    """Return 404 when the uploaded drawing does not exist."""

    client = create_client(tmp_path, monkeypatch)

    def raise_not_found(_):
        raise DrawingNotFoundError("Uploaded drawing does not exist.")

    monkeypatch.setattr(
        inspection,
        "extract_drawing_dimensions",
        raise_not_found,
    )

    response = client.get(f"/drawings/{uuid4()}/dimensions")

    assert response.status_code == 404


def test_drawing_dimension_api_returns_422_for_extraction_failure(
    tmp_path,
    monkeypatch,
):
    """Return standardized 422 when dimension extraction fails."""

    client = create_client(tmp_path, monkeypatch)

    def raise_extraction_error(_):
        raise DrawingDimensionExtractionError("Drawing dimension extraction failed.")

    monkeypatch.setattr(
        inspection,
        "extract_drawing_dimensions",
        raise_extraction_error,
    )

    response = client.get(f"/drawings/{uuid4()}/dimensions")

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "http_422"
    assert response.json()["error"]["message"] == "Request failed"
    assert response.json()["request_id"]


def test_drawing_dimension_api_returns_422_for_invalid_uuid(
    tmp_path,
    monkeypatch,
):
    """Reject malformed drawing identifiers."""

    client = create_client(tmp_path, monkeypatch)

    response = client.get("/drawings/not-a-valid-uuid/dimensions")

    assert response.status_code == 422
