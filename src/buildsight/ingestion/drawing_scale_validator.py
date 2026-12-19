from uuid import UUID

from buildsight.ingestion.drawing_inspector import DrawingNotFoundError
from buildsight.ingestion.drawing_scale_detector import detect_drawing_scales
from buildsight.ingestion.schemas import (
    DrawingScalePageValidation,
    DrawingScaleValidationResponse,
)


class DrawingScaleValidationError(Exception):
    """Raised when drawing scale validation fails."""


def validate_drawing_scales(
    file_id: UUID,
) -> DrawingScaleValidationResponse:
    """Validate page-level consistency of detected scale annotations.

    This checks annotation presence and multiplicity only. It does not
    verify physical dimensions or drawing geometry.
    """

    try:
        detection = detect_drawing_scales(file_id)

        pages: list[DrawingScalePageValidation] = []

        for page_number in range(1, detection.page_count + 1):
            page_scales = [scale for scale in detection.scales if scale.page_number == page_number]

            if not page_scales:
                page_status = "not_detected"
            elif len(page_scales) == 1:
                page_status = "single_scale"
            else:
                page_status = "multiple_scales"

            pages.append(
                DrawingScalePageValidation(
                    page_number=page_number,
                    status=page_status,
                    detected_scale_count=len(page_scales),
                    scales=page_scales,
                    requires_manual_review=page_status == "multiple_scales",
                )
            )

        pages_without_scale = sum(page.status == "not_detected" for page in pages)

        pages_with_multiple_scales = sum(page.status == "multiple_scales" for page in pages)

        return DrawingScaleValidationResponse(
            file_id=detection.file_id,
            filename=detection.filename,
            page_count=detection.page_count,
            pages=pages,
            pages_without_scale=pages_without_scale,
            pages_with_multiple_scales=pages_with_multiple_scales,
            requires_manual_review=pages_with_multiple_scales > 0,
        )

    except DrawingNotFoundError:
        raise
    except DrawingScaleValidationError:
        raise
    except Exception as exc:
        raise DrawingScaleValidationError("Drawing scale validation failed.") from exc
