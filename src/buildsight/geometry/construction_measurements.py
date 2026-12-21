from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from buildsight.geometry.construction_elements import (
    ConstructionElementCollection,
    ConstructionElementType,
)
from buildsight.geometry.geometry_association import (
    GeometryAssociationError,
    associate_construction_elements,
)
from buildsight.geometry.measurement_engine import (
    MeasurementRecord,
    MeasurementType,
    measure_length,
    measure_rectangle_area,
    measure_rectangle_perimeter,
)
from buildsight.ingestion.schemas import DrawingGeometryExtractionResponse
from buildsight.native_geometry import (
    LineSegment2D,
    Point2D,
    Rectangle2D,
    rectangle_area,
    rectangle_perimeter,
    segment_length,
)

MAX_CONSTRUCTION_MEASUREMENTS = 1000


class ConstructionMeasurementError(ValueError):
    """Raised when construction-element measurements cannot be calculated."""


class DrawingSpaceMeasurement(BaseModel):
    """A measurement expressed only in the source drawing's coordinate units."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    measurement_type: MeasurementType
    drawing_value: float = Field(gt=0)
    drawing_unit: str = "drawing_units"


class ConstructionElementMeasurement(BaseModel):
    """Measurements and traceability metadata for one construction element."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    element_id: str
    element_type: ConstructionElementType
    page_number: int = Field(ge=1, le=20)
    geometry_index: int = Field(ge=0, le=4999)
    drawing_measurements: tuple[DrawingSpaceMeasurement, ...] = Field(
        min_length=1,
        max_length=2,
    )
    scaled_measurements: tuple[MeasurementRecord, ...] = ()


class ConstructionMeasurementResult(BaseModel):
    """Construction measurements for one validated drawing page."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    page_number: int = Field(ge=1, le=20)
    element_count: int = Field(ge=1, le=MAX_CONSTRUCTION_MEASUREMENTS)
    geometry_count: int = Field(ge=0, le=5000)
    scale_applied: bool
    measurements: tuple[ConstructionElementMeasurement, ...] = Field(
        min_length=1,
        max_length=MAX_CONSTRUCTION_MEASUREMENTS,
    )


def _build_line(
    primitive,
) -> LineSegment2D:
    return LineSegment2D(
        start=Point2D(x=primitive.x1, y=primitive.y1),
        end=Point2D(x=primitive.x2, y=primitive.y2),
    )


def _build_rectangle(
    primitive,
) -> Rectangle2D:
    return Rectangle2D(
        minimum=Point2D(x=primitive.x1, y=primitive.y1),
        maximum=Point2D(x=primitive.x2, y=primitive.y2),
    )


def measure_construction_elements(
    collection: ConstructionElementCollection,
    extraction: DrawingGeometryExtractionResponse,
    scale_numerator: int | None = None,
    scale_denominator: int | None = None,
    output_unit: str = "m",
) -> ConstructionMeasurementResult:
    """Calculate drawing-space and optional scale-aware element measurements.

    Lines produce a length. Rectangles produce an area and perimeter.
    Without an explicit scale, values are reported only in drawing_units.
    The scale-aware measurement engine interprets drawing coordinates as
    paper millimetres, so callers must provide geometry in that unit when
    requesting real-world measurements.
    """

    if (scale_numerator is None) != (scale_denominator is None):
        raise ConstructionMeasurementError(
            "Scale numerator and denominator must be supplied together."
        )

    try:
        associations = associate_construction_elements(collection, extraction)
    except (GeometryAssociationError, TypeError, ValueError) as exc:
        raise ConstructionMeasurementError(
            f"Unable to validate construction geometry associations: {exc}"
        ) from exc

    results = []

    for element, association in zip(
        collection.elements,
        associations.associations,
        strict=True,
    ):
        primitive = extraction.geometries[association.geometry_index]

        try:
            if association.geometry_type.value == "line":
                segment = _build_line(primitive)
                drawing_measurements = (
                    DrawingSpaceMeasurement(
                        measurement_type=MeasurementType.LENGTH,
                        drawing_value=segment_length(segment),
                    ),
                )

                scaled_measurements = ()
                if scale_numerator is not None:
                    scaled_measurements = (
                        measure_length(
                            segment,
                            scale_numerator,
                            scale_denominator,
                            output_unit,
                        ),
                    )

            else:
                rectangle = _build_rectangle(primitive)
                drawing_measurements = (
                    DrawingSpaceMeasurement(
                        measurement_type=MeasurementType.AREA,
                        drawing_value=rectangle_area(rectangle),
                    ),
                    DrawingSpaceMeasurement(
                        measurement_type=MeasurementType.PERIMETER,
                        drawing_value=rectangle_perimeter(rectangle),
                    ),
                )

                scaled_measurements = ()
                if scale_numerator is not None:
                    scaled_measurements = (
                        measure_rectangle_area(
                            rectangle,
                            scale_numerator,
                            scale_denominator,
                            output_unit,
                        ),
                        measure_rectangle_perimeter(
                            rectangle,
                            scale_numerator,
                            scale_denominator,
                            output_unit,
                        ),
                    )

        except (TypeError, ValueError, RuntimeError, AttributeError, OverflowError) as exc:
            raise ConstructionMeasurementError(
                f"Unable to measure element {element.element_id} "
                f"at geometry index {association.geometry_index}."
            ) from exc

        results.append(
            ConstructionElementMeasurement(
                element_id=str(element.element_id),
                element_type=element.element_type,
                page_number=association.page_number,
                geometry_index=association.geometry_index,
                drawing_measurements=drawing_measurements,
                scaled_measurements=scaled_measurements,
            )
        )

    return ConstructionMeasurementResult(
        page_number=associations.page_number,
        element_count=len(results),
        geometry_count=associations.geometry_count,
        scale_applied=scale_numerator is not None,
        measurements=tuple(results),
    )
