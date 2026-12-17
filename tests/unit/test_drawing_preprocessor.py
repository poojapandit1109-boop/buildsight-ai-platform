from uuid import uuid4

import numpy as np
import pytest
from PIL import Image
from pypdf import PdfWriter

from buildsight.ingestion import drawing_inspector, drawing_preprocessor
from buildsight.ingestion.drawing_inspector import DrawingNotFoundError
from buildsight.ingestion.drawing_preprocessor import (
    DrawingPreprocessingError,
    preprocess_drawing,
)


@pytest.fixture
def storage(tmp_path, monkeypatch):
    upload_directory = tmp_path / "uploads"
    processed_directory = tmp_path / "processed"

    upload_directory.mkdir()

    monkeypatch.setattr(
        drawing_inspector,
        "UPLOAD_DIRECTORY",
        upload_directory,
    )
    monkeypatch.setattr(
        drawing_preprocessor,
        "PROCESSED_DIRECTORY",
        processed_directory,
    )

    return upload_directory, processed_directory


def test_preprocess_png_creates_three_outputs_and_preserves_original(storage):
    upload_directory, processed_directory = storage

    file_id = uuid4()
    source_path = upload_directory / f"{file_id}.png"

    pixels = np.full((300, 400, 3), 255, dtype=np.uint8)
    pixels[100:200, 100:300] = 0

    Image.fromarray(pixels).save(source_path)

    original_bytes = source_path.read_bytes()

    outputs = preprocess_drawing(file_id)

    assert len(outputs) == 3
    assert all(path.exists() for path in outputs)

    assert outputs[0].name == "page_001.png"
    assert outputs[1].name == "page_001_gray.png"
    assert outputs[2].name == "page_001_binary.png"

    assert all(path.parent == processed_directory / str(file_id) for path in outputs)

    assert source_path.read_bytes() == original_bytes

    with Image.open(outputs[0]) as image:
        assert image.mode == "RGB"
        assert image.size == (400, 300)

    with Image.open(outputs[1]) as image:
        assert image.mode == "L"

    with Image.open(outputs[2]) as image:
        assert image.mode == "L"


def test_preprocess_pdf_renders_pages(storage):
    upload_directory, processed_directory = storage

    file_id = uuid4()
    source_path = upload_directory / f"{file_id}.pdf"

    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)

    with source_path.open("wb") as output:
        writer.write(output)

    original_bytes = source_path.read_bytes()

    outputs = preprocess_drawing(file_id)

    assert len(outputs) == 3
    assert all(path.exists() for path in outputs)

    assert outputs[0].name == "page_001.png"
    assert outputs[1].name == "page_001_gray.png"
    assert outputs[2].name == "page_001_binary.png"

    assert source_path.read_bytes() == original_bytes
    assert all(path.parent == processed_directory / str(file_id) for path in outputs)


def test_preprocess_rejects_invalid_dpi(storage):
    upload_directory, _ = storage

    file_id = uuid4()
    source_path = upload_directory / f"{file_id}.png"

    Image.new("RGB", (100, 100), "white").save(source_path)

    with pytest.raises(DrawingPreprocessingError, match="DPI"):
        preprocess_drawing(file_id, dpi=300)


def test_preprocess_rejects_missing_drawing(storage):
    with pytest.raises(DrawingNotFoundError):
        preprocess_drawing(uuid4())


def test_preprocess_rejects_pdf_over_page_limit(storage):
    upload_directory, _ = storage

    file_id = uuid4()
    source_path = upload_directory / f"{file_id}.pdf"

    writer = PdfWriter()

    for _ in range(drawing_preprocessor.MAX_PDF_PAGES + 1):
        writer.add_blank_page(width=612, height=792)

    with source_path.open("wb") as output:
        writer.write(output)

    with pytest.raises(DrawingPreprocessingError, match="page"):
        preprocess_drawing(file_id)


def test_preprocess_small_image_uses_safe_thresholding(storage):
    upload_directory, _ = storage

    file_id = uuid4()
    source_path = upload_directory / f"{file_id}.png"

    Image.new("RGB", (16, 16), "white").save(source_path)

    outputs = preprocess_drawing(file_id)

    assert len(outputs) == 3
    assert all(path.exists() for path in outputs)

    with Image.open(outputs[2]) as image:
        assert image.mode == "L"
        assert image.size == (16, 16)
