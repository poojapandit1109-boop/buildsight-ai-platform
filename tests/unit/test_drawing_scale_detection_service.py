from uuid import uuid4

import pytest

from buildsight.ingestion import drawing_scale_detector
from buildsight.ingestion.drawing_inspector import DrawingNotFoundError
from buildsight.ingestion.drawing_ocr import DrawingOCRError
from buildsight.ingestion.schemas import (
    DrawingOCRPage,
    DrawingOCRResponse,
)


def make_ocr_response(file_id, pages):
    return DrawingOCRResponse(
        file_id=file_id,
        filename="architectural-plan.pdf",
        page_count=len(pages),
        pages=pages,
        total_characters=sum(page.character_count for page in pages),
        truncated=False,
    )


def test_detect_drawing_scales_from_multiple_ocr_pages(monkeypatch):
    file_id = uuid4()

    pages = [
        DrawingOCRPage(
            page_number=1,
            text="FLOOR PLAN SCALE 1:100",
            character_count=23,
            is_empty=False,
        ),
        DrawingOCRPage(
            page_number=2,
            text="DETAIL SCALE 1:20",
            character_count=17,
            is_empty=False,
        ),
    ]

    ocr_response = make_ocr_response(file_id, pages)

    monkeypatch.setattr(
        drawing_scale_detector,
        "extract_drawing_ocr",
        lambda requested_file_id: ocr_response,
    )

    response = drawing_scale_detector.detect_drawing_scales(file_id)

    assert response.file_id == file_id
    assert response.filename == "architectural-plan.pdf"
    assert response.page_count == 2
    assert response.scale_count == 2
    assert [
        (scale.page_number, scale.numerator, scale.denominator) for scale in response.scales
    ] == [
        (1, 1, 100),
        (2, 1, 20),
    ]


def test_detect_drawing_scales_returns_empty_result_when_no_scales_found(
    monkeypatch,
):
    file_id = uuid4()

    pages = [
        DrawingOCRPage(
            page_number=1,
            text="GROUND FLOOR PLAN",
            character_count=17,
            is_empty=False,
        ),
    ]

    ocr_response = make_ocr_response(file_id, pages)

    monkeypatch.setattr(
        drawing_scale_detector,
        "extract_drawing_ocr",
        lambda requested_file_id: ocr_response,
    )

    response = drawing_scale_detector.detect_drawing_scales(file_id)

    assert response.scale_count == 0
    assert response.scales == []
    assert response.page_count == 1


def test_detect_drawing_scales_enforces_document_wide_limit(monkeypatch):
    file_id = uuid4()

    pages = [
        DrawingOCRPage(
            page_number=1,
            text="1:10; 1:20",
            character_count=12,
            is_empty=False,
        ),
        DrawingOCRPage(
            page_number=2,
            text="1:30; 1:40",
            character_count=12,
            is_empty=False,
        ),
    ]

    ocr_response = make_ocr_response(file_id, pages)

    monkeypatch.setattr(
        drawing_scale_detector,
        "extract_drawing_ocr",
        lambda requested_file_id: ocr_response,
    )
    monkeypatch.setattr(drawing_scale_detector, "MAX_SCALES", 3)

    response = drawing_scale_detector.detect_drawing_scales(file_id)

    assert response.scale_count == 3
    assert [(scale.page_number, scale.denominator) for scale in response.scales] == [
        (1, 10),
        (1, 20),
        (2, 30),
    ]


def test_detect_drawing_scales_preserves_drawing_not_found_error(monkeypatch):
    file_id = uuid4()

    def raise_not_found(requested_file_id):
        raise DrawingNotFoundError("Drawing was not found.")

    monkeypatch.setattr(
        drawing_scale_detector,
        "extract_drawing_ocr",
        raise_not_found,
    )

    with pytest.raises(DrawingNotFoundError, match="Drawing was not found"):
        drawing_scale_detector.detect_drawing_scales(file_id)


def test_detect_drawing_scales_wraps_ocr_error(monkeypatch):
    file_id = uuid4()

    def raise_ocr_error(requested_file_id):
        raise DrawingOCRError("Tesseract OCR is unavailable.")

    monkeypatch.setattr(
        drawing_scale_detector,
        "extract_drawing_ocr",
        raise_ocr_error,
    )

    with pytest.raises(
        drawing_scale_detector.DrawingScaleDetectionError,
        match="drawing OCR failed",
    ) as exc_info:
        drawing_scale_detector.detect_drawing_scales(file_id)

    assert isinstance(exc_info.value.__cause__, DrawingOCRError)


def test_detect_drawing_scales_wraps_unexpected_errors(monkeypatch):
    file_id = uuid4()

    def raise_unexpected_error(requested_file_id):
        raise RuntimeError("Unexpected failure.")

    monkeypatch.setattr(
        drawing_scale_detector,
        "extract_drawing_ocr",
        raise_unexpected_error,
    )

    with pytest.raises(
        drawing_scale_detector.DrawingScaleDetectionError,
        match="Drawing scale detection failed",
    ):
        drawing_scale_detector.detect_drawing_scales(file_id)
