from uuid import uuid4

import pytest

from buildsight.ingestion import drawing_scale_validator
from buildsight.ingestion.drawing_scale_validator import (
    DrawingScaleValidationError,
    validate_drawing_scales,
)
from buildsight.ingestion.schemas import (
    DrawingScale,
    DrawingScaleDetectionResponse,
)


def make_detection_response(
    page_count: int,
    scales: list[DrawingScale],
) -> DrawingScaleDetectionResponse:
    return DrawingScaleDetectionResponse(
        file_id=uuid4(),
        filename="architectural-plan.pdf",
        page_count=page_count,
        scales=scales,
        scale_count=len(scales),
    )


def test_validate_drawing_scales_reports_page_statuses(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    detection = make_detection_response(
        page_count=3,
        scales=[
            DrawingScale(
                page_number=1,
                raw_text="1:100",
                numerator=1,
                denominator=100,
            ),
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
    )

    monkeypatch.setattr(
        drawing_scale_validator,
        "detect_drawing_scales",
        lambda file_id: detection,
    )

    result = validate_drawing_scales(detection.file_id)

    assert result.page_count == 3
    assert result.pages_without_scale == 1
    assert result.pages_with_multiple_scales == 1
    assert result.requires_manual_review is True

    assert [page.status for page in result.pages] == [
        "single_scale",
        "not_detected",
        "multiple_scales",
    ]

    assert result.pages[0].requires_manual_review is False
    assert result.pages[1].requires_manual_review is False
    assert result.pages[2].requires_manual_review is True


def test_validate_drawing_scales_accepts_single_scale_per_page(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    detection = make_detection_response(
        page_count=2,
        scales=[
            DrawingScale(
                page_number=1,
                raw_text="1:100",
                numerator=1,
                denominator=100,
            ),
            DrawingScale(
                page_number=2,
                raw_text="1:50",
                numerator=1,
                denominator=50,
            ),
        ],
    )

    monkeypatch.setattr(
        drawing_scale_validator,
        "detect_drawing_scales",
        lambda file_id: detection,
    )

    result = validate_drawing_scales(detection.file_id)

    assert result.pages_without_scale == 0
    assert result.pages_with_multiple_scales == 0
    assert result.requires_manual_review is False
    assert all(page.status == "single_scale" for page in result.pages)


def test_validate_drawing_scales_handles_no_detected_scales(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    detection = make_detection_response(
        page_count=3,
        scales=[],
    )

    monkeypatch.setattr(
        drawing_scale_validator,
        "detect_drawing_scales",
        lambda file_id: detection,
    )

    result = validate_drawing_scales(detection.file_id)

    assert result.pages_without_scale == 3
    assert result.pages_with_multiple_scales == 0
    assert result.requires_manual_review is False
    assert all(page.status == "not_detected" for page in result.pages)


def test_validate_drawing_scales_wraps_detection_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original_error = RuntimeError("Simulated detection failure")

    def raise_detection_error(file_id):
        raise original_error

    monkeypatch.setattr(
        drawing_scale_validator,
        "detect_drawing_scales",
        raise_detection_error,
    )

    with pytest.raises(
        DrawingScaleValidationError,
        match="Drawing scale validation failed",
    ) as exc_info:
        validate_drawing_scales(uuid4())

    assert exc_info.value.__cause__ is original_error


def test_validate_drawing_scales_preserves_missing_drawing_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from buildsight.ingestion.drawing_inspector import DrawingNotFoundError

    original_error = DrawingNotFoundError("Drawing not found")

    def raise_missing_drawing(file_id):
        raise original_error

    monkeypatch.setattr(
        drawing_scale_validator,
        "detect_drawing_scales",
        raise_missing_drawing,
    )

    with pytest.raises(DrawingNotFoundError) as exc_info:
        validate_drawing_scales(uuid4())

    assert exc_info.value is original_error
