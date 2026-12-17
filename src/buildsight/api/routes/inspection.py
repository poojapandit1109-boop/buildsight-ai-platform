from uuid import UUID

from fastapi import APIRouter, HTTPException, status

from buildsight.ingestion.drawing_inspector import (
    DrawingInspectionError,
    DrawingNotFoundError,
    inspect_drawing,
)
from buildsight.ingestion.schemas import DrawingInspectionResponse

router = APIRouter(prefix="/drawings", tags=["drawing-inspection"])


@router.get(
    "/{file_id}/inspect",
    response_model=DrawingInspectionResponse,
    summary="Inspect an uploaded architectural drawing",
)
def inspect_uploaded_drawing(
    file_id: UUID,
) -> DrawingInspectionResponse:
    """Return document structure and image/PDF metadata."""

    try:
        return inspect_drawing(file_id)

    except DrawingNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc

    except DrawingInspectionError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc
