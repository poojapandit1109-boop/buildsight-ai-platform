from uuid import uuid4

from fastapi.testclient import TestClient
from PIL import Image
from pypdf import PdfWriter

from buildsight.api.app import create_app
from buildsight.api.routes import drawings
from buildsight.ingestion import drawing_inspector


def create_client(tmp_path, monkeypatch):
    monkeypatch.setattr(drawings, "UPLOAD_DIRECTORY", tmp_path)
    monkeypatch.setattr(drawing_inspector, "UPLOAD_DIRECTORY", tmp_path)
    return TestClient(create_app())


def test_inspect_valid_png_returns_image_metadata(tmp_path, monkeypatch):
    client = create_client(tmp_path, monkeypatch)
    file_id = uuid4()

    Image.new("RGB", (1200, 800)).save(tmp_path / f"{file_id}.png")

    response = client.get(f"/drawings/{file_id}/inspect")

    assert response.status_code == 200

    body = response.json()

    assert body["file_id"] == str(file_id)
    assert body["document_type"] == "image"
    assert body["width"] == 1200
    assert body["height"] == 800
    assert body["image_format"] == "PNG"
    assert body["color_mode"] == "RGB"


def test_inspect_valid_pdf_returns_page_count(tmp_path, monkeypatch):
    client = create_client(tmp_path, monkeypatch)
    file_id = uuid4()

    writer = PdfWriter()
    writer.add_blank_page(width=1000, height=700)

    with (tmp_path / f"{file_id}.pdf").open("wb") as file:
        writer.write(file)

    response = client.get(f"/drawings/{file_id}/inspect")

    assert response.status_code == 200

    body = response.json()

    assert body["file_id"] == str(file_id)
    assert body["document_type"] == "pdf"
    assert body["page_count"] == 1
    assert body["content_type"] == "application/pdf"


def test_inspect_missing_drawing_returns_404(tmp_path, monkeypatch):
    client = create_client(tmp_path, monkeypatch)

    response = client.get(f"/drawings/{uuid4()}/inspect")

    assert response.status_code == 404


def test_inspect_corrupted_image_returns_422(tmp_path, monkeypatch):
    client = create_client(tmp_path, monkeypatch)
    file_id = uuid4()

    (tmp_path / f"{file_id}.png").write_bytes(b"invalid-image")

    response = client.get(f"/drawings/{file_id}/inspect")

    assert response.status_code == 422


def test_inspect_corrupted_pdf_returns_422(tmp_path, monkeypatch):
    client = create_client(tmp_path, monkeypatch)
    file_id = uuid4()

    (tmp_path / f"{file_id}.pdf").write_bytes(b"%PDF-invalid")

    response = client.get(f"/drawings/{file_id}/inspect")

    assert response.status_code == 422


def test_inspect_invalid_uuid_returns_422(tmp_path, monkeypatch):
    client = create_client(tmp_path, monkeypatch)

    response = client.get("/drawings/not-a-uuid/inspect")

    assert response.status_code == 422
