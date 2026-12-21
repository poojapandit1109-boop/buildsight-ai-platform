from __future__ import annotations

import math
from dataclasses import dataclass
from enum import StrEnum
from typing import Final

from buildsight.native_geometry import (
    LineSegment2D,
    Rectangle2D,
    rectangle_area,
    rectangle_perimeter,
    segment_length,
)

UNIT_TO_MM: Final[dict[str, float]] = {
    "mm": 1.0,
    "cm": 10.0,
    "m": 1000.0,
    "in": 25.4,
    "ft": 304.8,
}

MAX_REAL_WORLD_MM: Final[float] = 1_000_000_000.0
MAX_REAL_WORLD_MM2: Final[float] = 1_000_000_000_000.0


class MeasurementError(ValueError):
    """Raised when a construction measurement cannot be calculated."""


class MeasurementType(StrEnum):
    LENGTH = "length"
    AREA = "area"
    PERIMETER = "perimeter"


@dataclass(frozen=True, slots=True)
class MeasurementRecord:
    measurement_type: MeasurementType
    drawing_value: float
    drawing_unit: str
    scale_numerator: int
    scale_denominator: int
    real_world_value: float
    output_unit: str
    real_world_value_base_units: float
    base_unit: str


def _validate_scale(numerator: int, denominator: int) -> None:
    if isinstance(numerator, bool) or not isinstance(numerator, int):
        raise MeasurementError("Scale numerator must be an integer.")

    if isinstance(denominator, bool) or not isinstance(denominator, int):
        raise MeasurementError("Scale denominator must be an integer.")

    if not 1 <= numerator <= 1000:
        raise MeasurementError("Scale numerator must be between 1 and 1000.")

    if not 1 <= denominator <= 100000:
        raise MeasurementError("Scale denominator must be between 1 and 100000.")


def _validate_unit(unit: str) -> None:
    if not isinstance(unit, str) or unit not in UNIT_TO_MM:
        raise MeasurementError(f"Unsupported measurement unit: {unit!r}.")


def _validate_finite(value: float, name: str) -> None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise MeasurementError(f"{name} must be numeric.")

    try:
        valid = math.isfinite(value) and value > 0
    except OverflowError:
        valid = False

    if not valid:
        raise MeasurementError(f"{name} must be finite and positive.")


def _validate_request(
    scale_numerator: int,
    scale_denominator: int,
    output_unit: str,
) -> None:
    _validate_scale(scale_numerator, scale_denominator)
    _validate_unit(output_unit)


def _build_record(
    measurement_type: MeasurementType,
    drawing_value: float,
    scale_numerator: int,
    scale_denominator: int,
    output_unit: str,
    dimension: int,
) -> MeasurementRecord:
    _validate_finite(drawing_value, "Drawing measurement")

    try:
        scale_factor = scale_denominator / scale_numerator
        base_value = drawing_value * scale_factor**dimension
    except (OverflowError, ZeroDivisionError) as exc:
        raise MeasurementError("Calculated measurement exceeds supported limits.") from exc

    maximum = MAX_REAL_WORLD_MM if dimension == 1 else MAX_REAL_WORLD_MM2

    if not math.isfinite(base_value) or base_value <= 0 or base_value > maximum:
        raise MeasurementError("Calculated measurement exceeds supported limits.")

    output_factor = UNIT_TO_MM[output_unit] ** dimension
    real_world_value = base_value / output_factor

    if not math.isfinite(real_world_value) or real_world_value <= 0:
        raise MeasurementError("Calculated output measurement is invalid.")

    base_unit = "mm" if dimension == 1 else "mm²"
    formatted_output_unit = output_unit if dimension == 1 else f"{output_unit}²"

    return MeasurementRecord(
        measurement_type=measurement_type,
        drawing_value=drawing_value,
        drawing_unit=base_unit,
        scale_numerator=scale_numerator,
        scale_denominator=scale_denominator,
        real_world_value=real_world_value,
        output_unit=formatted_output_unit,
        real_world_value_base_units=base_value,
        base_unit=base_unit,
    )


def measure_length(
    segment: LineSegment2D,
    scale_numerator: int,
    scale_denominator: int,
    output_unit: str = "m",
) -> MeasurementRecord:
    """Measure a line whose drawing coordinates are in paper millimetres."""
    _validate_request(scale_numerator, scale_denominator, output_unit)

    if not isinstance(segment, LineSegment2D):
        raise MeasurementError("Segment must be a LineSegment2D.")

    try:
        drawing_length = segment_length(segment)
    except (TypeError, ValueError, RuntimeError, AttributeError, OverflowError) as exc:
        raise MeasurementError("Unable to calculate drawing-space length.") from exc

    return _build_record(
        MeasurementType.LENGTH,
        drawing_length,
        scale_numerator,
        scale_denominator,
        output_unit,
        dimension=1,
    )


def measure_rectangle_area(
    rectangle: Rectangle2D,
    scale_numerator: int,
    scale_denominator: int,
    output_unit: str = "m",
) -> MeasurementRecord:
    """Measure a rectangle whose drawing coordinates are in paper millimetres."""
    _validate_request(scale_numerator, scale_denominator, output_unit)

    if not isinstance(rectangle, Rectangle2D):
        raise MeasurementError("Rectangle must be a Rectangle2D.")

    try:
        drawing_area = rectangle_area(rectangle)
    except (TypeError, ValueError, RuntimeError, AttributeError, OverflowError) as exc:
        raise MeasurementError("Unable to calculate drawing-space area.") from exc

    return _build_record(
        MeasurementType.AREA,
        drawing_area,
        scale_numerator,
        scale_denominator,
        output_unit,
        dimension=2,
    )


def measure_rectangle_perimeter(
    rectangle: Rectangle2D,
    scale_numerator: int,
    scale_denominator: int,
    output_unit: str = "m",
) -> MeasurementRecord:
    """Measure a rectangular perimeter in drawing-space millimetres."""
    _validate_request(scale_numerator, scale_denominator, output_unit)

    if not isinstance(rectangle, Rectangle2D):
        raise MeasurementError("Rectangle must be a Rectangle2D.")

    try:
        drawing_perimeter = rectangle_perimeter(rectangle)
    except (TypeError, ValueError, RuntimeError, AttributeError, OverflowError) as exc:
        raise MeasurementError("Unable to calculate drawing-space perimeter.") from exc

    return _build_record(
        MeasurementType.PERIMETER,
        drawing_perimeter,
        scale_numerator,
        scale_denominator,
        output_unit,
        dimension=1,
    )
