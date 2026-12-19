from typing import Final

from buildsight.ingestion.schemas import (
    DrawingMeasurementRequest,
    DrawingMeasurementResponse,
)

UNIT_TO_MM: Final[dict[str, float]] = {
    "mm": 1.0,
    "cm": 10.0,
    "m": 1000.0,
    "in": 25.4,
    "ft": 304.8,
}

MAX_REAL_WORLD_MM: Final[float] = 1_000_000_000


class DrawingMeasurementError(Exception):
    """Raised when scale-aware drawing measurement fails."""


def calculate_drawing_measurement(
    request: DrawingMeasurementRequest,
) -> DrawingMeasurementResponse:
    """Convert a paper-space measurement into a real-world measurement.

    The scale is expressed as a ratio such as 1:100.
    A paper measurement is converted to millimetres before applying
    the scale ratio and converting to the requested output unit.
    """

    try:
        paper_to_mm = UNIT_TO_MM[request.paper_unit]
        output_to_mm = UNIT_TO_MM[request.output_unit]

        paper_value_mm = request.paper_value * paper_to_mm

        scale_factor = request.scale_denominator / request.scale_numerator

        real_world_value_mm = paper_value_mm * scale_factor

        if real_world_value_mm <= 0 or real_world_value_mm > MAX_REAL_WORLD_MM:
            raise DrawingMeasurementError(
                "Calculated real-world measurement exceeds supported limits."
            )

        real_world_value = real_world_value_mm / output_to_mm

        return DrawingMeasurementResponse(
            paper_value=request.paper_value,
            paper_unit=request.paper_unit,
            scale_numerator=request.scale_numerator,
            scale_denominator=request.scale_denominator,
            real_world_value=real_world_value,
            output_unit=request.output_unit,
            real_world_value_mm=real_world_value_mm,
        )

    except DrawingMeasurementError:
        raise
    except Exception as exc:
        raise DrawingMeasurementError("Unable to calculate drawing measurement.") from exc
