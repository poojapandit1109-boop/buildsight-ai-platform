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


def test_extract_text_from_valid_pdf(tmp_path, monkeypatch):
    client = create_client(tmp_path, monkeypatch)
    file_id = uuid4()

    writer = PdfWriter()
    writer.add_blank_page(width=1000, height=700)

    with (tmp_path / f"{file_id}.pdf").open("wb") as file:
        writer.write(file)

    response = client.get(f"/drawings/{file_id}/extract-text")

    assert response.status_code == 200
    assert response.json()["file_id"] == str(file_id)


def test_extract_text_missing_drawing_returns_404(tmp_path, monkeypatch):
    client = create_client(tmp_path, monkeypatch)

    response = client.get(f"/drawings/{uuid4()}/extract-text")

    assert response.status_code == 404


def test_extract_text_corrupted_pdf_returns_422(tmp_path, monkeypatch):
    client = create_client(tmp_path, monkeypatch)
    file_id = uuid4()

    (tmp_path / f"{file_id}.pdf").write_bytes(b"%PDF-invalid")

    response = client.get(f"/drawings/{file_id}/extract-text")

    assert response.status_code == 422


def test_extract_text_unsupported_image_returns_422(tmp_path, monkeypatch):
    client = create_client(tmp_path, monkeypatch)
    file_id = uuid4()

    Image.new("RGB", (800, 600)).save(tmp_path / f"{file_id}.png")

    response = client.get(f"/drawings/{file_id}/extract-text")

    assert response.status_code == 422


def test_extract_text_invalid_uuid_returns_422(tmp_path, monkeypatch):
    client = create_client(tmp_path, monkeypatch)

    response = client.get("/drawings/not-a-uuid/extract-text")

    assert response.status_code == 422
