import re
from typing import Final
from uuid import UUID

from buildsight.ingestion.drawing_inspector import DrawingNotFoundError
from buildsight.ingestion.drawing_ocr import (
    DrawingOCRError,
    extract_drawing_ocr,
)
from buildsight.ingestion.schemas import (
    DrawingDimension,
    DrawingDimensionExtractionResponse,
)

MAX_DIMENSIONS: Final[int] = 1000

DIAMETER_PREFIX: Final[str] = r"(?P<diameter>(?:%%|DIA)\s*)?"

METRIC_PATTERN: Final[re.Pattern] = re.compile(
    r"(?<![A-Za-z0-9.-])(?P<diameter>%%|DIA)?\s*"
    r"(?P<value>\d+(?:[.,]\d+)?)\s*"
    r"(?P<unit>millimeters?|millimetres?|mm|centimeters?|centimetres?|cm|meters?|metres?|m)\b",
    re.IGNORECASE,
)

IMPERIAL_PATTERN: Final[re.Pattern] = re.compile(
    r"(?<![A-Za-z0-9.-])(?P<diameter>%%|DIA)?\s*"
    r"(?P<feet>\d+(?:\.\d+)?)\s*'\s*-?\s*"
    r"(?P<inches>\d+(?:\.\d+)?)\s*(?:\"|IN\b)",
    re.IGNORECASE,
)

SINGLE_IMPERIAL_PATTERN: Final[re.Pattern] = re.compile(
    r"(?<![A-Za-z0-9.-])(?P<diameter>%%|DIA)?\s*"
    r"(?P<value>\d+(?:[.,]\d+)?)\s*"
    r"(?P<unit>inches|inch|in|ft|feet|foot|\"|')"
    r"(?![A-Za-z])",
    re.IGNORECASE,
)

UNIT_ALIASES: Final[dict[str, str]] = {
    "millimeter": "mm",
    "millimeters": "mm",
    "millimetre": "mm",
    "millimetres": "mm",
    "centimeter": "cm",
    "centimeters": "cm",
    "centimetre": "cm",
    "centimetres": "cm",
    "meter": "m",
    "meters": "m",
    "metre": "m",
    "metres": "m",
    "inch": "in",
    "inches": "in",
    "foot": "ft",
    "feet": "ft",
}

UNIT_TO_MM: Final[dict[str, float]] = {
    "mm": 1.0,
    "cm": 10.0,
    "m": 1000.0,
    "in": 25.4,
    "ft": 304.8,
}


class DrawingDimensionExtractionError(Exception):
    """Raised when dimension extraction from a drawing fails."""


def _parse_number(value: str) -> float:
    """Convert a drawing measurement into a numeric value."""

    return float(value.replace(",", "."))


def _normalize_unit(unit: str) -> str:
    """Normalize unit aliases into supported unit abbreviations."""

    normalized = unit.lower()

    return UNIT_ALIASES.get(normalized, normalized)


def _build_dimension(
    page_number: int,
    raw_text: str,
    value: float,
    unit: str,
    diameter: bool,
) -> DrawingDimension | None:
    """Build a validated dimension with its millimetre equivalent."""

    if value <= 0:
        return None

    normalized_unit = _normalize_unit(unit)
    multiplier = UNIT_TO_MM.get(normalized_unit)

    if multiplier is None:
        return None

    value_mm = value * multiplier

    if value_mm > 1_000_000_000:
        return None

    return DrawingDimension(
        page_number=page_number,
        raw_text=raw_text.strip(),
        value=value,
        unit=normalized_unit,
        value_mm=round(value_mm, 4),
        dimension_type="diameter" if diameter else "linear",
    )


def parse_drawing_dimensions(
    text: str,
    page_number: int,
) -> list[DrawingDimension]:
    """Extract explicitly unit-labelled measurements from page text."""

    dimensions: list[DrawingDimension] = []
    occupied_spans: list[tuple[int, int]] = []

    for match in IMPERIAL_PATTERN.finditer(text):
        feet = _parse_number(match.group("feet"))
        inches = _parse_number(match.group("inches"))
        total_feet = feet + inches / 12

        dimension = _build_dimension(
            page_number=page_number,
            raw_text=match.group(0),
            value=total_feet,
            unit="ft",
            diameter=bool(match.group("diameter")),
        )

        if dimension is not None:
            dimensions.append(dimension)
            occupied_spans.append(match.span())

    for pattern in (METRIC_PATTERN, SINGLE_IMPERIAL_PATTERN):
        for match in pattern.finditer(text):
            if any(start <= match.start() < end for start, end in occupied_spans):
                continue

            unit = match.group("unit")
            value = _parse_number(match.group("value"))

            if unit in ("'", '"'):
                normalized_unit = "ft" if unit == "'" else "in"
            else:
                normalized_unit = _normalize_unit(unit)

            dimension = _build_dimension(
                page_number=page_number,
                raw_text=match.group(0),
                value=value,
                unit=normalized_unit,
                diameter=bool(match.group("diameter")),
            )

            if dimension is not None:
                dimensions.append(dimension)
                occupied_spans.append(match.span())

            if len(dimensions) >= MAX_DIMENSIONS:
                return dimensions

    return dimensions


def extract_drawing_dimensions(
    file_id: UUID,
) -> DrawingDimensionExtractionResponse:
    """Extract and normalize dimensions from an uploaded drawing using OCR."""

    try:
        ocr_response = extract_drawing_ocr(file_id)

        dimensions: list[DrawingDimension] = []

        for page in ocr_response.pages:
            remaining = MAX_DIMENSIONS - len(dimensions)

            if remaining <= 0:
                break

            page_dimensions = parse_drawing_dimensions(
                page.text,
                page.page_number,
            )

            dimensions.extend(page_dimensions[:remaining])

        return DrawingDimensionExtractionResponse(
            file_id=ocr_response.file_id,
            filename=ocr_response.filename,
            page_count=ocr_response.page_count,
            dimensions=dimensions,
            dimension_count=len(dimensions),
        )

    except DrawingNotFoundError:
        raise
    except DrawingOCRError as exc:
        raise DrawingDimensionExtractionError(
            "Unable to extract dimensions because drawing OCR failed."
        ) from exc
    except DrawingDimensionExtractionError:
        raise
    except Exception as exc:
        raise DrawingDimensionExtractionError("Drawing dimension extraction failed.") from exc
