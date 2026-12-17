from uuid import UUID

import pytest
from fastapi.testclient import TestClient

from buildsight.api.app import create_app
from buildsight.api.routes import drawings


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(drawings, "UPLOAD_DIRECTORY", tmp_path)
    return TestClient(create_app())


@pytest.mark.parametrize(
    ("filename", "content_type", "content"),
    [
        ("floor-plan.pdf", "application/pdf", b"%PDF-1.7\nSample PDF drawing"),
        ("floor-plan.png", "image/png", b"\x89PNG\r\n\x1a\nSample PNG drawing"),
        ("floor-plan.jpg", "image/jpeg", b"\xff\xd8\xffSample JPEG drawing"),
        ("floor-plan.jpeg", "image/jpeg", b"\xff\xd8\xffSample JPEG drawing"),
    ],
)
def test_upload_accepts_supported_drawing_formats(client, filename, content_type, content):
    response = client.post(
        "/drawings/upload",
        files={"file": (filename, content, content_type)},
    )

    assert response.status_code == 201

    body = response.json()

    assert UUID(body["file_id"])
    assert body["filename"] == filename
    assert body["content_type"] == content_type
    assert body["size_bytes"] == len(content)
    assert body["status"] == "stored"


def test_upload_stores_file_using_generated_identifier(client, tmp_path):
    content = b"%PDF-1.7\nSample drawing"

    response = client.post(
        "/drawings/upload",
        files={"file": ("plan.pdf", content, "application/pdf")},
    )

    assert response.status_code == 201

    body = response.json()
    file_id = UUID(body["file_id"])

    stored_files = list(tmp_path.iterdir())

    assert len(stored_files) == 1
    assert stored_files[0].name == f"{file_id}.pdf"
    assert stored_files[0].read_bytes() == content


def test_upload_sanitizes_path_components_in_filename(client):
    response = client.post(
        "/drawings/upload",
        files={
            "file": (
                "..\\..\\private.pdf",
                b"%PDF-1.7\nSample drawing",
                "application/pdf",
            )
        },
    )

    assert response.status_code == 201
    assert response.json()["filename"] == "private.pdf"


def test_upload_rejects_unsupported_extension(client, tmp_path):
    response = client.post(
        "/drawings/upload",
        files={"file": ("drawing.txt", b"%PDF-1.7\nText", "text/plain")},
    )

    assert response.status_code == 415
    assert list(tmp_path.iterdir()) == []


def test_upload_rejects_mismatched_content_type(client, tmp_path):
    response = client.post(
        "/drawings/upload",
        files={"file": ("drawing.pdf", b"%PDF-1.7\nSample", "image/png")},
    )

    assert response.status_code == 415
    assert list(tmp_path.iterdir()) == []


def test_upload_rejects_invalid_file_signature(client, tmp_path):
    response = client.post(
        "/drawings/upload",
        files={"file": ("drawing.pdf", b"This is not a PDF", "application/pdf")},
    )

    assert response.status_code == 400
    assert list(tmp_path.iterdir()) == []


def test_upload_rejects_empty_file(client, tmp_path):
    response = client.post(
        "/drawings/upload",
        files={"file": ("empty.pdf", b"", "application/pdf")},
    )

    assert response.status_code == 400
    assert list(tmp_path.iterdir()) == []


def test_upload_rejects_oversized_file(client, tmp_path):
    oversized_content = b"%PDF-" + b"A" * drawings.MAX_UPLOAD_BYTES

    response = client.post(
        "/drawings/upload",
        files={
            "file": (
                "oversized.pdf",
                oversized_content,
                "application/pdf",
            )
        },
    )

    assert response.status_code == 413
    assert list(tmp_path.iterdir()) == []


def test_upload_never_uses_client_filename_as_storage_path(client, tmp_path):
    response = client.post(
        "/drawings/upload",
        files={
            "file": (
                "C:\\Users\\Public\\plan.pdf",
                b"%PDF-1.7\nSample drawing",
                "application/pdf",
            )
        },
    )

    assert response.status_code == 201

    stored_files = list(tmp_path.iterdir())

    assert len(stored_files) == 1
    assert stored_files[0].parent == tmp_path
    assert stored_files[0].name.endswith(".pdf")
    assert stored_files[0].name != "plan.pdf"
