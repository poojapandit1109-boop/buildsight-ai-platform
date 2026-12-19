from math import hypot

from buildsight.ingestion.schemas import (
    DrawingGeometryAnalysisResponse,
    DrawingGeometryExtractionRequest,
)


class DrawingGeometryAnalysisError(Exception):
    """Raised when drawing geometry analysis fails."""


def analyze_drawing_geometry(
    request: DrawingGeometryExtractionRequest,
) -> DrawingGeometryAnalysisResponse:
    """Calculate measurements and summary statistics for drawing geometry."""

    try:
        analyzed_geometries = []
        line_count = 0
        rectangle_count = 0

        total_line_length = 0.0
        total_rectangle_area = 0.0
        total_rectangle_perimeter = 0.0

        for geometry in request.geometries:
            if geometry.geometry_type == "line":
                length = hypot(
                    geometry.x2 - geometry.x1,
                    geometry.y2 - geometry.y1,
                )

                analyzed_geometries.append(
                    {
                        "geometry_type": "line",
                        "length": length,
                    }
                )

                line_count += 1
                total_line_length += length

            elif geometry.geometry_type == "rectangle":
                width = geometry.x2 - geometry.x1
                height = geometry.y2 - geometry.y1
                area = width * height
                perimeter = 2 * (width + height)

                analyzed_geometries.append(
                    {
                        "geometry_type": "rectangle",
                        "width": width,
                        "height": height,
                        "area": area,
                        "perimeter": perimeter,
                    }
                )

                rectangle_count += 1
                total_rectangle_area += area
                total_rectangle_perimeter += perimeter

        return DrawingGeometryAnalysisResponse(
            page_number=request.page_number,
            geometry_count=len(request.geometries),
            line_count=line_count,
            rectangle_count=rectangle_count,
            total_line_length=total_line_length,
            total_rectangle_area=total_rectangle_area,
            total_rectangle_perimeter=total_rectangle_perimeter,
            geometries=analyzed_geometries,
            measurement_unit="drawing_units",
        )

    except Exception as exc:
        raise DrawingGeometryAnalysisError("Unable to analyze drawing geometry.") from exc
