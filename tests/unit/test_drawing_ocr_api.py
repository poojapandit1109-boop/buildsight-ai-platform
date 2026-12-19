from uuid import uuid4

from fastapi.testclient import TestClient

from buildsight.api.app import create_app
from buildsight.api.routes import drawings, inspection
from buildsight.ingestion import drawing_inspector
from buildsight.ingestion.drawing_ocr import DrawingOCRError
from buildsight.ingestion.schemas import (
    DrawingOCRPage,
    DrawingOCRResponse,
)


def create_client(tmp_path, monkeypatch):
    """Create an API client with an isolated upload directory."""

    monkeypatch.setattr(drawings, "UPLOAD_DIRECTORY", tmp_path)
    monkeypatch.setattr(drawing_inspector, "UPLOAD_DIRECTORY", tmp_path)

    return TestClient(create_app())


def test_drawing_ocr_api_returns_extracted_text(tmp_path, monkeypatch):
    """Return structured OCR results for an uploaded drawing."""

    client = create_client(tmp_path, monkeypatch)
    file_id = uuid4()

    expected_response = DrawingOCRResponse(
        file_id=file_id,
        filename="sample.png",
        page_count=1,
        pages=[
            DrawingOCRPage(
                page_number=1,
                text="BUILDING PLAN",
                character_count=13,
                is_empty=False,
                truncated=False,
            )
        ],
        total_characters=13,
        truncated=False,
    )

    monkeypatch.setattr(
        inspection,
        "extract_drawing_ocr",
        lambda _: expected_response,
    )

    response = client.get(f"/drawings/{file_id}/ocr")

    assert response.status_code == 200
    assert response.json()["file_id"] == str(file_id)
    assert response.json()["filename"] == "sample.png"
    assert response.json()["page_count"] == 1
    assert response.json()["pages"][0]["text"] == "BUILDING PLAN"
    assert response.json()["total_characters"] == 13


def test_drawing_ocr_api_returns_404_for_missing_file(tmp_path, monkeypatch):
    """Return 404 when the uploaded drawing does not exist."""

    client = create_client(tmp_path, monkeypatch)
    file_id = uuid4()

    response = client.get(f"/drawings/{file_id}/ocr")

    assert response.status_code == 404


def test_drawing_ocr_api_returns_422_for_ocr_failure(tmp_path, monkeypatch):
    """Return 422 when OCR extraction fails."""

    client = create_client(tmp_path, monkeypatch)

    def raise_ocr_error(_):
        raise DrawingOCRError("OCR extraction failed.")

    monkeypatch.setattr(
        inspection,
        "extract_drawing_ocr",
        raise_ocr_error,
    )

    response = client.get(f"/drawings/{uuid4()}/ocr")

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "http_422"
    assert response.json()["error"]["message"] == "Request failed"
    assert response.json()["request_id"]


def test_drawing_ocr_api_returns_422_for_invalid_uuid(tmp_path, monkeypatch):
    """Reject malformed drawing identifiers."""

    client = create_client(tmp_path, monkeypatch)

    response = client.get("/drawings/not-a-valid-uuid/ocr")

    assert response.status_code == 422
