from uuid import uuid4

import pytest
from PIL import Image
from pypdf import PdfWriter

from buildsight.ingestion import drawing_inspector
from buildsight.ingestion.drawing_inspector import (
    DrawingInspectionError,
    DrawingNotFoundError,
    inspect_drawing,
)


@pytest.fixture
def upload_directory(tmp_path, monkeypatch):
    monkeypatch.setattr(
        drawing_inspector,
        "UPLOAD_DIRECTORY",
        tmp_path,
    )
    return tmp_path


def test_inspect_valid_png(upload_directory):
    file_id = uuid4()
    path = upload_directory / f"{file_id}.png"

    Image.new("RGB", (1200, 800)).save(path)

    result = inspect_drawing(file_id)

    assert result.file_id == file_id
    assert result.document_type == "image"
    assert result.content_type == "image/png"
    assert result.width == 1200
    assert result.height == 800
    assert result.image_format == "PNG"
    assert result.color_mode == "RGB"


def test_inspect_valid_jpeg(upload_directory):
    file_id = uuid4()
    path = upload_directory / f"{file_id}.jpg"

    Image.new("RGB", (640, 480)).save(path, format="JPEG")

    result = inspect_drawing(file_id)

    assert result.document_type == "image"
    assert result.content_type == "image/jpeg"
    assert result.width == 640
    assert result.height == 480
    assert result.image_format == "JPEG"


def test_inspect_valid_pdf(upload_directory):
    file_id = uuid4()
    path = upload_directory / f"{file_id}.pdf"

    writer = PdfWriter()
    writer.add_blank_page(width=1000, height=700)

    with path.open("wb") as file:
        writer.write(file)

    result = inspect_drawing(file_id)

    assert result.file_id == file_id
    assert result.document_type == "pdf"
    assert result.content_type == "application/pdf"
    assert result.page_count == 1
    assert result.width is None
    assert result.height is None


def test_missing_drawing_raises_not_found(upload_directory):
    with pytest.raises(DrawingNotFoundError):
        inspect_drawing(uuid4())


def test_corrupted_png_raises_inspection_error(upload_directory):
    file_id = uuid4()
    path = upload_directory / f"{file_id}.png"
    path.write_bytes(b"not-a-valid-png")

    with pytest.raises(DrawingInspectionError):
        inspect_drawing(file_id)


def test_corrupted_pdf_raises_inspection_error(upload_directory):
    file_id = uuid4()
    path = upload_directory / f"{file_id}.pdf"
    path.write_bytes(b"%PDF-invalid-document")

    with pytest.raises(DrawingInspectionError):
        inspect_drawing(file_id)


def test_empty_drawing_raises_inspection_error(upload_directory):
    file_id = uuid4()
    path = upload_directory / f"{file_id}.png"
    path.write_bytes(b"")

    with pytest.raises(DrawingInspectionError):
        inspect_drawing(file_id)


def test_image_extension_mismatch_raises_error(upload_directory):
    file_id = uuid4()
    path = upload_directory / f"{file_id}.png"

    Image.new("RGB", (100, 100)).save(path, format="JPEG")

    with pytest.raises(DrawingInspectionError):
        inspect_drawing(file_id)
