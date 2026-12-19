from buildsight.ingestion.schemas import (
    DrawingGeometryExtractionRequest,
    DrawingGeometryExtractionResponse,
)


class DrawingGeometryExtractionError(Exception):
    """Raised when drawing geometry extraction fails."""


def extract_drawing_geometry(
    request: DrawingGeometryExtractionRequest,
) -> DrawingGeometryExtractionResponse:
    """Validate and return structured geometry primitives for a drawing page."""

    try:
        geometries = request.geometries

        return DrawingGeometryExtractionResponse(
            page_number=request.page_number,
            geometries=geometries,
            geometry_count=len(geometries),
        )

    except Exception as exc:
        raise DrawingGeometryExtractionError("Unable to extract drawing geometry.") from exc
