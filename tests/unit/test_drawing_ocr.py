from pathlib import Path
from uuid import uuid4

import pytest
from PIL import Image

from buildsight.ingestion import drawing_ocr
from buildsight.ingestion.drawing_ocr import (
    DrawingOCRError,
    extract_drawing_ocr,
)


def prepare_ocr_inputs(tmp_path: Path, monkeypatch) -> list[Path]:
    """Prepare source and preprocessed images without invoking the preprocessor."""

    source_path = tmp_path / "sample.pdf"
    source_path.write_bytes(b"test drawing")

    page_paths = []

    for page_number in (2, 1):
        image_path = tmp_path / f"page_{page_number:03d}_binary.png"
        Image.new("RGB", (20, 20), "white").save(image_path)
        page_paths.append(image_path)

    monkeypatch.setattr(
        drawing_ocr,
        "_resolve_drawing_path",
        lambda _: (source_path, ".pdf"),
    )
    monkeypatch.setattr(
        drawing_ocr,
        "_configure_tesseract",
        lambda: None,
    )
    monkeypatch.setattr(
        drawing_ocr,
        "preprocess_drawing",
        lambda _: page_paths,
    )

    return page_paths


def test_extract_drawing_ocr_processes_pages_in_order(
    tmp_path,
    monkeypatch,
):
    prepare_ocr_inputs(tmp_path, monkeypatch)

    results = iter(["FIRST PAGE TEXT", "SECOND PAGE TEXT"])

    monkeypatch.setattr(
        drawing_ocr.pytesseract,
        "image_to_string",
        lambda *args, **kwargs: next(results),
    )

    response = extract_drawing_ocr(uuid4())

    assert response.filename == "sample.pdf"
    assert response.page_count == 2
    assert [page.page_number for page in response.pages] == [1, 2]
    assert [page.text for page in response.pages] == [
        "FIRST PAGE TEXT",
        "SECOND PAGE TEXT",
    ]
    assert response.total_characters == len("FIRST PAGE TEXTSECOND PAGE TEXT")
    assert response.truncated is False


def test_extract_drawing_ocr_enforces_character_limits(
    tmp_path,
    monkeypatch,
):
    prepare_ocr_inputs(tmp_path, monkeypatch)

    monkeypatch.setattr(drawing_ocr, "MAX_CHARS_PER_PAGE", 5)
    monkeypatch.setattr(drawing_ocr, "MAX_TOTAL_CHARS", 8)

    results = iter(["abcdef", "ghijkl"])

    monkeypatch.setattr(
        drawing_ocr.pytesseract,
        "image_to_string",
        lambda *args, **kwargs: next(results),
    )

    response = extract_drawing_ocr(uuid4())

    assert response.total_characters == 8
    assert response.pages[0].text == "abcde"
    assert response.pages[1].text == "ghi"
    assert response.pages[0].truncated is True
    assert response.pages[1].truncated is True
    assert response.truncated is True


def test_extract_drawing_ocr_rejects_missing_preprocessed_pages(
    tmp_path,
    monkeypatch,
):
    prepare_ocr_inputs(tmp_path, monkeypatch)

    monkeypatch.setattr(
        drawing_ocr,
        "preprocess_drawing",
        lambda _: [],
    )

    with pytest.raises(DrawingOCRError, match="No preprocessed drawing pages"):
        extract_drawing_ocr(uuid4())


def test_extract_drawing_ocr_handles_tesseract_failure(
    tmp_path,
    monkeypatch,
):
    prepare_ocr_inputs(tmp_path, monkeypatch)

    def fail_ocr(*args, **kwargs):
        raise RuntimeError("Tesseract timed out")

    monkeypatch.setattr(
        drawing_ocr.pytesseract,
        "image_to_string",
        fail_ocr,
    )

    with pytest.raises(DrawingOCRError, match="OCR failed on drawing page 1"):
        extract_drawing_ocr(uuid4())


def test_extract_drawing_ocr_handles_tesseract_configuration_failure(
    tmp_path,
    monkeypatch,
):
    prepare_ocr_inputs(tmp_path, monkeypatch)

    def fail_configuration():
        raise DrawingOCRError("Tesseract is unavailable.")

    monkeypatch.setattr(
        drawing_ocr,
        "_configure_tesseract",
        fail_configuration,
    )

    with pytest.raises(DrawingOCRError, match="Tesseract is unavailable"):
        extract_drawing_ocr(uuid4())
