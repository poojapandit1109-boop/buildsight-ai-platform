from math import atan2, degrees

from buildsight.ingestion.schemas import (
    DrawingGeometryClassification,
    DrawingGeometryClassificationRequest,
    DrawingGeometryClassificationResponse,
)


class DrawingGeometryClassificationError(Exception):
    """Raised when drawing geometry classification fails."""


def classify_drawing_geometry(
    request: DrawingGeometryClassificationRequest,
) -> DrawingGeometryClassificationResponse:
    """Classify line orientation and rectangle proportions deterministically."""

    try:
        classifications = []

        angle_tolerance = request.line_angle_tolerance_degrees
        square_ratio_tolerance = request.rectangle_square_ratio_tolerance

        for index, geometry in enumerate(request.geometries):
            if geometry.geometry_type == "line":
                delta_x = abs(geometry.x2 - geometry.x1)
                delta_y = abs(geometry.y2 - geometry.y1)

                angle = degrees(atan2(delta_y, delta_x))

                if angle <= angle_tolerance:
                    orientation = "horizontal"
                elif (90.0 - angle) <= angle_tolerance:
                    orientation = "vertical"
                else:
                    orientation = "diagonal"

                classifications.append(
                    DrawingGeometryClassification(
                        geometry_index=index,
                        geometry_type="line",
                        orientation=orientation,
                        angle_degrees=angle,
                    )
                )

            elif geometry.geometry_type == "rectangle":
                width = geometry.x2 - geometry.x1
                height = geometry.y2 - geometry.y1
                aspect_ratio = width / height

                if 1.0 / square_ratio_tolerance <= aspect_ratio <= square_ratio_tolerance:
                    shape_class = "square_like"
                elif aspect_ratio > square_ratio_tolerance:
                    shape_class = "wide"
                else:
                    shape_class = "tall"

                classifications.append(
                    DrawingGeometryClassification(
                        geometry_index=index,
                        geometry_type="rectangle",
                        shape_class=shape_class,
                        aspect_ratio=aspect_ratio,
                    )
                )

        return DrawingGeometryClassificationResponse(
            page_number=request.page_number,
            geometry_count=len(request.geometries),
            classifications=classifications,
        )

    except Exception as exc:
        raise DrawingGeometryClassificationError("Unable to classify drawing geometry.") from exc
