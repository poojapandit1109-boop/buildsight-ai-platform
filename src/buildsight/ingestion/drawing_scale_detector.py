import re
from typing import Final
from uuid import UUID

from buildsight.ingestion.drawing_inspector import DrawingNotFoundError
from buildsight.ingestion.drawing_ocr import (
    DrawingOCRError,
    extract_drawing_ocr,
)
from buildsight.ingestion.schemas import (
    DrawingScale,
    DrawingScaleDetectionResponse,
)

MAX_SCALES: Final[int] = 100
MAX_NUMERATOR: Final[int] = 1000
MAX_DENOMINATOR: Final[int] = 100000

SCALE_PATTERN: Final[re.Pattern] = re.compile(
    r"(?<![A-Za-z0-9.-])"
    r"(?:(?:SCALE)\s*(?:[:=])?\s*)?"
    r"(?P<numerator>\d{1,4})\s*"
    r"(?P<separator>[:/])\s*"
    r"(?P<denominator>\d{1,6})"
    r"(?![A-Za-z0-9])",
    re.IGNORECASE,
)


class DrawingScaleDetectionError(Exception):
    """Raised when drawing scale detection fails."""


def parse_drawing_scales(
    text: str,
    page_number: int,
) -> list[DrawingScale]:
    """Extract valid scale annotations from drawing text."""

    if page_number < 1:
        raise ValueError("Page number must be greater than zero.")

    scales: list[DrawingScale] = []
    seen: set[tuple[int, int]] = set()

    for match in SCALE_PATTERN.finditer(text):
        numerator = int(match.group("numerator"))
        denominator = int(match.group("denominator"))

        if numerator < 1 or numerator > MAX_NUMERATOR:
            continue

        if denominator < 1 or denominator > MAX_DENOMINATOR:
            continue

        ratio = (numerator, denominator)

        if ratio in seen:
            continue

        scales.append(
            DrawingScale(
                page_number=page_number,
                raw_text=match.group(0).strip(),
                numerator=numerator,
                denominator=denominator,
            )
        )

        seen.add(ratio)

        if len(scales) >= MAX_SCALES:
            break

    return scales


def detect_drawing_scales(
    file_id: UUID,
) -> DrawingScaleDetectionResponse:
    """Detect scale annotations across all OCR pages of an uploaded drawing."""

    try:
        ocr_response = extract_drawing_ocr(file_id)

        scales: list[DrawingScale] = []

        for page in ocr_response.pages:
            remaining = MAX_SCALES - len(scales)

            if remaining <= 0:
                break

            page_scales = parse_drawing_scales(
                page.text,
                page.page_number,
            )

            scales.extend(page_scales[:remaining])

        return DrawingScaleDetectionResponse(
            file_id=ocr_response.file_id,
            filename=ocr_response.filename,
            page_count=ocr_response.page_count,
            scales=scales,
            scale_count=len(scales),
        )

    except DrawingNotFoundError:
        raise
    except DrawingOCRError as exc:
        raise DrawingScaleDetectionError(
            "Unable to detect drawing scales because drawing OCR failed."
        ) from exc
    except DrawingScaleDetectionError:
        raise
    except Exception as exc:
        raise DrawingScaleDetectionError("Drawing scale detection failed.") from exc
