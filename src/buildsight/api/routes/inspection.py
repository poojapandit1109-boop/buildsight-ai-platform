from uuid import UUID

from fastapi import APIRouter, HTTPException, status

from buildsight.ingestion.drawing_component_detector import (
    DrawingComponentDetectionError,
    detect_drawing_components,
)
from buildsight.ingestion.drawing_dimension_extractor import (
    DrawingDimensionExtractionError,
    extract_drawing_dimensions,
)
from buildsight.ingestion.drawing_geometry_analyzer import (
    DrawingGeometryAnalysisError,
    analyze_drawing_geometry,
)
from buildsight.ingestion.drawing_geometry_classifier import (
    DrawingGeometryClassificationError,
    classify_drawing_geometry,
)
from buildsight.ingestion.drawing_geometry_extractor import (
    DrawingGeometryExtractionError,
    extract_drawing_geometry,
)
from buildsight.ingestion.drawing_geometry_validator import (
    DrawingGeometryValidationError,
    validate_drawing_geometry,
)
from buildsight.ingestion.drawing_inspector import (
    DrawingInspectionError,
    DrawingNotFoundError,
    inspect_drawing,
)
from buildsight.ingestion.drawing_measurement import (
    DrawingMeasurementError,
    calculate_drawing_measurement,
)
from buildsight.ingestion.drawing_ocr import (
    DrawingOCRError,
    extract_drawing_ocr,
)
from buildsight.ingestion.drawing_region_detector import (
    DrawingRegionDetectionError,
    detect_drawing_regions,
)
from buildsight.ingestion.drawing_scale_detector import (
    DrawingScaleDetectionError,
    detect_drawing_scales,
)
from buildsight.ingestion.drawing_scale_validator import (
    DrawingScaleValidationError,
    validate_drawing_scales,
)
from buildsight.ingestion.drawing_spatial_relationship_detector import (
    DrawingSpatialRelationshipError,
    detect_drawing_spatial_relationships,
)
from buildsight.ingestion.drawing_text_extractor import (
    DrawingTextExtractionError,
    extract_drawing_text,
)
from buildsight.ingestion.drawing_topology_analyzer import (
    DrawingTopologyError,
    analyze_drawing_topology,
)
from buildsight.ingestion.schemas import (
    DrawingComponentDetectionRequest,
    DrawingComponentDetectionResponse,
    DrawingDimensionExtractionResponse,
    DrawingGeometryAnalysisResponse,
    DrawingGeometryClassificationRequest,
    DrawingGeometryClassificationResponse,
    DrawingGeometryExtractionRequest,
    DrawingGeometryExtractionResponse,
    DrawingGeometryValidationRequest,
    DrawingGeometryValidationResponse,
    DrawingInspectionResponse,
    DrawingMeasurementRequest,
    DrawingMeasurementResponse,
    DrawingOCRResponse,
    DrawingRegionRequest,
    DrawingRegionResponse,
    DrawingScaleDetectionResponse,
    DrawingScaleValidationResponse,
    DrawingSpatialRelationshipRequest,
    DrawingSpatialRelationshipResponse,
    DrawingTextExtractionResponse,
    DrawingTopologyRequest,
    DrawingTopologyResponse,
)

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


@router.get(
    "/{file_id}/extract-text",
    response_model=DrawingTextExtractionResponse,
    summary="Extract native text from an uploaded PDF drawing",
)
def extract_uploaded_drawing_text(
    file_id: UUID,
) -> DrawingTextExtractionResponse:
    """Extract bounded native text from an uploaded PDF drawing."""

    try:
        return extract_drawing_text(file_id)

    except DrawingNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc

    except DrawingTextExtractionError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc


@router.get(
    "/{file_id}/ocr",
    response_model=DrawingOCRResponse,
    summary="Extract text using local OCR from an uploaded drawing",
)
def extract_uploaded_drawing_ocr(
    file_id: UUID,
) -> DrawingOCRResponse:
    """Extract bounded OCR text from a scanned PDF, PNG, or JPEG drawing."""

    try:
        return extract_drawing_ocr(file_id)

    except DrawingNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc

    except (DrawingInspectionError, DrawingOCRError) as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc


@router.get(
    "/{file_id}/dimensions",
    response_model=DrawingDimensionExtractionResponse,
    summary="Extract dimensions from an uploaded architectural drawing",
)
def extract_uploaded_drawing_dimensions(
    file_id: UUID,
) -> DrawingDimensionExtractionResponse:
    """Extract and normalize explicitly labelled drawing dimensions."""

    try:
        return extract_drawing_dimensions(file_id)

    except DrawingNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc

    except (
        DrawingInspectionError,
        DrawingDimensionExtractionError,
    ) as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc


@router.get(
    "/{file_id}/scale",
    response_model=DrawingScaleDetectionResponse,
    summary="Detect scale annotations from an uploaded architectural drawing",
)
def detect_uploaded_drawing_scales(
    file_id: UUID,
) -> DrawingScaleDetectionResponse:
    """Detect and normalize scale annotations using local drawing OCR."""

    try:
        return detect_drawing_scales(file_id)

    except DrawingNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc

    except (
        DrawingInspectionError,
        DrawingScaleDetectionError,
    ) as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc


@router.get(
    "/{file_id}/scale/validate",
    response_model=DrawingScaleValidationResponse,
    summary="Validate scale annotation consistency across drawing pages",
)
def validate_uploaded_drawing_scales(
    file_id: UUID,
) -> DrawingScaleValidationResponse:
    """Validate detected scale annotations and flag pages for manual review."""

    try:
        return validate_drawing_scales(file_id)

    except DrawingNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc

    except DrawingScaleValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc


@router.post(
    "/measure",
    response_model=DrawingMeasurementResponse,
    summary="Calculate a real-world measurement using an explicit drawing scale",
)
def calculate_uploaded_drawing_measurement(
    request: DrawingMeasurementRequest,
) -> DrawingMeasurementResponse:
    """Calculate a real-world measurement from an explicit paper measurement and scale."""

    try:
        return calculate_drawing_measurement(request)

    except DrawingMeasurementError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc


@router.post(
    "/geometry/extract",
    response_model=DrawingGeometryExtractionResponse,
    summary="Validate and normalize explicit drawing geometry primitives",
)
def extract_uploaded_drawing_geometry(
    request: DrawingGeometryExtractionRequest,
) -> DrawingGeometryExtractionResponse:
    """Validate explicit vector-like geometry primitives for one drawing page."""

    try:
        return extract_drawing_geometry(request)

    except DrawingGeometryExtractionError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc


@router.post(
    "/geometry/analyze",
    response_model=DrawingGeometryAnalysisResponse,
    summary="Calculate measurements and summary statistics for drawing geometry",
)
def analyze_uploaded_drawing_geometry(
    request: DrawingGeometryExtractionRequest,
) -> DrawingGeometryAnalysisResponse:
    """Analyze explicit drawing geometry using drawing-coordinate units."""

    try:
        return analyze_drawing_geometry(request)

    except DrawingGeometryAnalysisError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc


@router.post(
    "/geometry/validate",
    response_model=DrawingGeometryValidationResponse,
    summary="Validate drawing geometry quality",
)
def validate_uploaded_drawing_geometry(
    request: DrawingGeometryValidationRequest,
) -> DrawingGeometryValidationResponse:
    """Check supplied geometry for duplicates, unusual lines, and overlaps."""

    try:
        return validate_drawing_geometry(request)

    except DrawingGeometryValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc


@router.post(
    "/geometry/classify",
    response_model=DrawingGeometryClassificationResponse,
    summary="Classify drawing geometry orientation and proportions",
)
def classify_uploaded_drawing_geometry(
    request: DrawingGeometryClassificationRequest,
) -> DrawingGeometryClassificationResponse:
    """Classify supplied lines and rectangles by geometric properties."""

    try:
        return classify_drawing_geometry(request)

    except DrawingGeometryClassificationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc


@router.post(
    "/geometry/detect",
    response_model=DrawingComponentDetectionResponse,
    summary="Detect geometry-based architectural component candidates",
)
def detect_uploaded_drawing_components(
    request: DrawingComponentDetectionRequest,
) -> DrawingComponentDetectionResponse:
    """Detect evidence-backed candidates from supplied geometry primitives."""

    try:
        return detect_drawing_components(request)

    except DrawingComponentDetectionError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc


@router.post(
    "/geometry/relationships",
    response_model=DrawingSpatialRelationshipResponse,
    summary="Detect spatial relationships between drawing geometries",
)
def detect_uploaded_drawing_spatial_relationships(
    request: DrawingSpatialRelationshipRequest,
) -> DrawingSpatialRelationshipResponse:
    """Detect relationships between explicitly supplied geometry primitives."""

    try:
        return detect_drawing_spatial_relationships(request)

    except DrawingSpatialRelationshipError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc


@router.post(
    "/geometry/topology",
    response_model=DrawingTopologyResponse,
    summary="Analyze connected drawing geometry groups",
)
def analyze_uploaded_drawing_topology(
    request: DrawingTopologyRequest,
) -> DrawingTopologyResponse:
    """Analyze connected groups and isolated geometry primitives."""

    try:
        return analyze_drawing_topology(request)

    except DrawingTopologyError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc

@router.post(
    "/geometry/regions",
    response_model=DrawingRegionResponse,
    summary="Detect enclosed drawing geometry regions",
)
def detect_uploaded_drawing_regions(
    request: DrawingRegionRequest,
) -> DrawingRegionResponse:
    """Detect bounded geometric faces in drawing primitives."""

    try:
        return detect_drawing_regions(request)

    except DrawingRegionDetectionError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc
