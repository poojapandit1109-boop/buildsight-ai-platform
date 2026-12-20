from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


class DrawingInspectionResponse(BaseModel):
    """Normalized inspection results for an architectural drawing."""

    model_config = ConfigDict(extra="forbid")

    file_id: UUID
    filename: str
    content_type: Literal["application/pdf", "image/png", "image/jpeg"]
    size_bytes: int = Field(gt=0)

    document_type: Literal["pdf", "image"]
    page_count: int | None = Field(default=None, ge=0)
    width: int | None = Field(default=None, gt=0)
    height: int | None = Field(default=None, gt=0)
    image_format: str | None = None
    color_mode: str | None = None

    metadata: dict[str, str] = Field(default_factory=dict)


class DrawingPageText(BaseModel):
    """Extracted text from an individual PDF page."""

    model_config = ConfigDict(extra="forbid")

    page_number: int = Field(ge=1)
    text: str = Field(max_length=20_000)
    character_count: int = Field(ge=0)
    is_empty: bool
    truncated: bool = False


class DrawingTextExtractionResponse(BaseModel):
    """Bounded native text extraction results for a drawing."""

    model_config = ConfigDict(extra="forbid")

    file_id: UUID
    filename: str
    page_count: int = Field(ge=1, le=20)
    pages: list[DrawingPageText] = Field(max_length=20)
    total_characters: int = Field(ge=0, le=200_000)
    truncated: bool = False


class DrawingOCRPage(BaseModel):
    """OCR results from an individual drawing page."""

    model_config = ConfigDict(extra="forbid")

    page_number: int = Field(ge=1)
    text: str = Field(max_length=20_000)
    character_count: int = Field(ge=0, le=20_000)
    is_empty: bool
    truncated: bool = False


class DrawingOCRResponse(BaseModel):
    """Bounded OCR results for an uploaded architectural drawing."""

    model_config = ConfigDict(extra="forbid")

    file_id: UUID
    filename: str
    page_count: int = Field(ge=1, le=20)
    pages: list[DrawingOCRPage] = Field(max_length=20)
    total_characters: int = Field(ge=0, le=200_000)
    truncated: bool = False


class DrawingDimension(BaseModel):
    """A normalized measurement extracted from an architectural drawing."""

    model_config = ConfigDict(extra="forbid")

    page_number: int = Field(ge=1)
    raw_text: str = Field(min_length=1, max_length=100)
    value: float = Field(gt=0, le=1_000_000)
    unit: Literal["mm", "cm", "m", "in", "ft"]
    value_mm: float = Field(gt=0, le=1_000_000_000)
    dimension_type: Literal["linear", "diameter"]


class DrawingDimensionExtractionResponse(BaseModel):
    """Structured dimension extraction results for an architectural drawing."""

    model_config = ConfigDict(extra="forbid")

    file_id: UUID
    filename: str
    page_count: int = Field(ge=1, le=20)
    dimensions: list[DrawingDimension] = Field(max_length=1000)
    dimension_count: int = Field(ge=0, le=1000)


class DrawingScale(BaseModel):
    """A normalized scale annotation detected on an architectural drawing."""

    model_config = ConfigDict(extra="forbid")

    page_number: int = Field(ge=1)
    raw_text: str = Field(min_length=1, max_length=100)
    numerator: int = Field(ge=1, le=1000)
    denominator: int = Field(ge=1, le=100000)


class DrawingScaleDetectionResponse(BaseModel):
    """Detected drawing scales across an uploaded architectural drawing."""

    model_config = ConfigDict(extra="forbid")

    file_id: UUID
    filename: str
    page_count: int = Field(ge=1, le=20)
    scales: list[DrawingScale] = Field(max_length=100)
    scale_count: int = Field(ge=0, le=100)


class DrawingScalePageValidation(BaseModel):
    """Scale annotation consistency result for one drawing page."""

    model_config = ConfigDict(extra="forbid")

    page_number: int = Field(ge=1)
    status: Literal["not_detected", "single_scale", "multiple_scales"]
    detected_scale_count: int = Field(ge=0, le=100)
    scales: list[DrawingScale] = Field(max_length=100)
    requires_manual_review: bool


class DrawingScaleValidationResponse(BaseModel):
    """Page-level scale annotation validation results."""

    model_config = ConfigDict(extra="forbid")

    file_id: UUID
    filename: str
    page_count: int = Field(ge=1, le=20)
    pages: list[DrawingScalePageValidation] = Field(max_length=20)
    pages_without_scale: int = Field(ge=0, le=20)
    pages_with_multiple_scales: int = Field(ge=0, le=20)
    requires_manual_review: bool


class DrawingMeasurementRequest(BaseModel):
    """Input for deterministic scale-aware drawing measurement."""

    model_config = ConfigDict(extra="forbid")

    paper_value: float = Field(gt=0, le=1_000_000)
    paper_unit: Literal["mm", "cm", "in"]
    scale_numerator: int = Field(ge=1, le=1000)
    scale_denominator: int = Field(ge=1, le=100000)
    output_unit: Literal["mm", "cm", "m", "in", "ft"] = "mm"


class DrawingMeasurementResponse(BaseModel):
    """Calculated real-world measurement using an explicit drawing scale."""

    model_config = ConfigDict(extra="forbid")

    paper_value: float = Field(gt=0, le=1_000_000)
    paper_unit: Literal["mm", "cm", "in"]
    scale_numerator: int = Field(ge=1, le=1000)
    scale_denominator: int = Field(ge=1, le=100000)
    real_world_value: float = Field(gt=0)
    output_unit: Literal["mm", "cm", "m", "in", "ft"]
    real_world_value_mm: float = Field(gt=0, le=1_000_000_000)


class DrawingGeometryPrimitive(BaseModel):
    """Validated line or rectangle geometry in drawing page coordinates."""

    model_config = ConfigDict(extra="forbid")

    geometry_type: Literal["line", "rectangle"]
    x1: float = Field(ge=-1_000_000, le=1_000_000)
    y1: float = Field(ge=-1_000_000, le=1_000_000)
    x2: float = Field(ge=-1_000_000, le=1_000_000)
    y2: float = Field(ge=-1_000_000, le=1_000_000)

    @model_validator(mode="after")
    def validate_geometry_coordinates(self):
        """Reject zero-length lines and invalid rectangle bounds."""

        if self.geometry_type == "line":
            if self.x1 == self.x2 and self.y1 == self.y2:
                raise ValueError("Line geometry must have non-zero length.")

        if self.geometry_type == "rectangle":
            if self.x2 <= self.x1 or self.y2 <= self.y1:
                raise ValueError("Rectangle coordinates must define positive width and height.")

        return self


class DrawingSpatialRelationshipRequest(BaseModel):
    """Input and tolerances for bounded spatial relationship detection."""

    model_config = ConfigDict(extra="forbid")

    page_number: int = Field(ge=1, le=20)
    geometries: list[DrawingGeometryPrimitive] = Field(
        min_length=1,
        max_length=300,
    )
    proximity_threshold: float = Field(default=10.0, gt=0, le=100_000)
    endpoint_tolerance: float = Field(default=1e-6, ge=0, le=100)
    line_angle_tolerance_degrees: float = Field(default=2.0, ge=0, le=15)
    alignment_distance: float = Field(default=1.0, ge=0, le=100_000)


class DrawingSpatialRelationship(BaseModel):
    """One geometric relationship between two supplied primitives."""

    model_config = ConfigDict(extra="forbid")

    geometry_index_a: int = Field(ge=0, le=299)
    geometry_index_b: int = Field(ge=0, le=299)
    relationship_type: Literal[
        "intersects",
        "connected",
        "nearby",
        "aligned",
        "contains",
    ]


class DrawingSpatialRelationshipResponse(BaseModel):
    """Spatial relationships detected on one drawing page."""

    model_config = ConfigDict(extra="forbid")

    page_number: int = Field(ge=1, le=20)
    geometry_count: int = Field(ge=1, le=300)
    relationship_count: int = Field(ge=0)
    relationships_truncated: bool
    relationships: list[DrawingSpatialRelationship] = Field(max_length=20_000)


class DrawingTopologyRequest(BaseModel):
    """Input for bounded drawing topology analysis."""

    model_config = ConfigDict(extra="forbid")

    page_number: int = Field(ge=1, le=20)
    geometries: list[DrawingGeometryPrimitive] = Field(
        min_length=1,
        max_length=300,
    )
    endpoint_tolerance: float = Field(
        default=1e-6,
        ge=0,
        le=100,
    )


class DrawingTopologyGroup(BaseModel):
    """A connected group of drawing geometries."""

    model_config = ConfigDict(extra="forbid")

    group_id: int = Field(ge=0, le=299)
    geometry_indices: list[int] = Field(
        min_length=1,
        max_length=300,
    )


class DrawingTopologyResponse(BaseModel):
    """Connected groups and isolated geometry indices."""

    model_config = ConfigDict(extra="forbid")

    page_number: int = Field(ge=1, le=20)
    geometry_count: int = Field(ge=1, le=300)
    group_count: int = Field(ge=1, le=300)
    isolated_geometry_count: int = Field(ge=0, le=300)
    groups: list[DrawingTopologyGroup] = Field(
        max_length=300,
    )
    isolated_geometry_indices: list[int] = Field(
        max_length=300,
    )


class DrawingGeometryExtractionRequest(BaseModel):
    """Input containing explicit geometry primitives for one drawing page."""

    model_config = ConfigDict(extra="forbid")

    page_number: int = Field(ge=1, le=20)
    geometries: list[DrawingGeometryPrimitive] = Field(
        min_length=1,
        max_length=5000,
    )


class DrawingGeometryExtractionResponse(BaseModel):
    """Structured geometry primitives for an architectural drawing page."""

    model_config = ConfigDict(extra="forbid")

    page_number: int = Field(ge=1, le=20)
    geometries: list[DrawingGeometryPrimitive] = Field(max_length=5000)
    geometry_count: int = Field(ge=0, le=5000)


class DrawingGeometryLineAnalysis(BaseModel):
    """Calculated length for a line geometry."""

    model_config = ConfigDict(extra="forbid")

    geometry_type: Literal["line"]
    length: float = Field(ge=0, le=3_000_000)


class DrawingGeometryRectangleAnalysis(BaseModel):
    """Calculated dimensions and area for a rectangle geometry."""

    model_config = ConfigDict(extra="forbid")

    geometry_type: Literal["rectangle"]
    width: float = Field(gt=0, le=2_000_000)
    height: float = Field(gt=0, le=2_000_000)
    area: float = Field(gt=0, le=4_000_000_000_000)
    perimeter: float = Field(gt=0, le=8_000_000)


class DrawingGeometryAnalysisResponse(BaseModel):
    """Calculated geometry measurements and page-level summary."""

    model_config = ConfigDict(extra="forbid")

    page_number: int = Field(ge=1, le=20)
    geometry_count: int = Field(ge=0, le=5000)
    line_count: int = Field(ge=0, le=5000)
    rectangle_count: int = Field(ge=0, le=5000)
    total_line_length: float = Field(ge=0, le=15_000_000_000)
    total_rectangle_area: float = Field(ge=0, le=20_000_000_000_000_000)
    total_rectangle_perimeter: float = Field(ge=0, le=40_000_000_000)
    geometries: list[DrawingGeometryLineAnalysis | DrawingGeometryRectangleAnalysis] = Field(
        max_length=5000
    )
    measurement_unit: Literal["drawing_units"]


class DrawingGeometryValidationRequest(BaseModel):
    """Input and configurable thresholds for geometry quality validation."""

    model_config = ConfigDict(extra="forbid")

    page_number: int = Field(ge=1, le=20)
    geometries: list[DrawingGeometryPrimitive] = Field(
        min_length=1,
        max_length=5000,
    )
    minimum_line_length: float = Field(default=1.0, gt=0, le=1_000_000)
    maximum_line_length: float = Field(default=100_000.0, gt=0, le=3_000_000)
    check_duplicates: bool = True
    check_rectangle_overlaps: bool = True

    @model_validator(mode="after")
    def validate_line_length_thresholds(self):
        """Ensure the maximum line length exceeds the minimum."""

        if self.maximum_line_length <= self.minimum_line_length:
            raise ValueError("Maximum line length must exceed minimum line length.")

        return self


class DrawingGeometryQualityIssue(BaseModel):
    """One detected geometry quality issue."""

    model_config = ConfigDict(extra="forbid")

    issue_type: Literal[
        "duplicate_geometry",
        "short_line",
        "long_line",
        "overlapping_rectangles",
    ]
    severity: Literal["warning"]
    message: str = Field(min_length=1, max_length=500)
    geometry_indices: list[int] = Field(min_length=1, max_length=2)


class DrawingGeometryValidationResponse(BaseModel):
    """Geometry quality validation results for one drawing page."""

    model_config = ConfigDict(extra="forbid")

    page_number: int = Field(ge=1, le=20)
    geometry_count: int = Field(ge=1, le=5000)
    issue_count: int = Field(ge=0)
    is_valid: bool
    issues_truncated: bool
    issues: list[DrawingGeometryQualityIssue] = Field(max_length=20_000)


class DrawingComponentDetectionRequest(BaseModel):
    """Input and thresholds for deterministic component candidate detection."""

    model_config = ConfigDict(extra="forbid")

    page_number: int = Field(ge=1, le=20)
    geometries: list[DrawingGeometryPrimitive] = Field(
        min_length=1,
        max_length=5000,
    )
    minimum_wall_axis_length: float = Field(default=100.0, gt=0, le=1_000_000)
    line_angle_tolerance_degrees: float = Field(default=5.0, ge=0, le=45)
    minimum_rectangle_area: float = Field(default=100.0, gt=0, le=1_000_000_000_000)


class DrawingComponentCandidate(BaseModel):
    """Evidence-backed geometric candidate, not a confirmed building component."""

    model_config = ConfigDict(extra="forbid")

    geometry_index: int = Field(ge=0, le=4999)
    candidate_type: Literal[
        "wall_axis_candidate",
        "rectangular_feature_candidate",
    ]
    geometry_type: Literal["line", "rectangle"]
    evidence: list[str] = Field(min_length=1, max_length=5)
    orientation: Literal["horizontal", "vertical"] | None = None
    length: float | None = Field(default=None, gt=0)
    area: float | None = Field(default=None, gt=0)
    aspect_ratio: float | None = Field(default=None, gt=0)

    @model_validator(mode="after")
    def validate_candidate_fields(self):
        """Ensure candidate measurements match the candidate type."""

        if self.candidate_type == "wall_axis_candidate":
            if self.geometry_type != "line":
                raise ValueError("Wall-axis candidates must reference line geometry.")
            if self.orientation is None or self.length is None:
                raise ValueError("Wall-axis candidates require orientation and length.")
            if self.area is not None or self.aspect_ratio is not None:
                raise ValueError("Wall-axis candidates cannot contain rectangle measurements.")

        if self.candidate_type == "rectangular_feature_candidate":
            if self.geometry_type != "rectangle":
                raise ValueError("Rectangular-feature candidates must reference rectangles.")
            if self.area is None or self.aspect_ratio is None:
                raise ValueError("Rectangular-feature candidates require area and aspect ratio.")
            if self.orientation is not None or self.length is not None:
                raise ValueError("Rectangular-feature candidates cannot contain line measurements.")

        return self


class DrawingComponentDetectionResponse(BaseModel):
    """Geometric component candidates detected on one drawing page."""

    model_config = ConfigDict(extra="forbid")

    page_number: int = Field(ge=1, le=20)
    geometry_count: int = Field(ge=1, le=5000)
    candidate_count: int = Field(ge=0, le=5000)
    candidates: list[DrawingComponentCandidate] = Field(max_length=5000)


class DrawingGeometryClassificationRequest(BaseModel):
    """Input and thresholds for deterministic geometry classification."""

    model_config = ConfigDict(extra="forbid")

    page_number: int = Field(ge=1, le=20)
    geometries: list[DrawingGeometryPrimitive] = Field(
        min_length=1,
        max_length=5000,
    )
    line_angle_tolerance_degrees: float = Field(default=5.0, ge=0, le=45)
    rectangle_square_ratio_tolerance: float = Field(default=1.1, gt=1, le=10)


class DrawingGeometryClassification(BaseModel):
    """Classification result for one geometry primitive."""

    model_config = ConfigDict(extra="forbid")

    geometry_index: int = Field(ge=0, le=4999)
    geometry_type: Literal["line", "rectangle"]
    orientation: Literal["horizontal", "vertical", "diagonal"] | None = None
    angle_degrees: float | None = Field(default=None, ge=0, le=90)
    shape_class: Literal["square_like", "wide", "tall"] | None = None
    aspect_ratio: float | None = Field(default=None, gt=0)

    @model_validator(mode="after")
    def validate_classification_fields(self):
        """Ensure classification fields match the geometry type."""

        if self.geometry_type == "line":
            if self.orientation is None or self.angle_degrees is None:
                raise ValueError("Line classifications require orientation and angle.")
            if self.shape_class is not None or self.aspect_ratio is not None:
                raise ValueError("Line classifications cannot contain rectangle fields.")

        if self.geometry_type == "rectangle":
            if self.shape_class is None or self.aspect_ratio is None:
                raise ValueError("Rectangle classifications require shape class and aspect ratio.")
            if self.orientation is not None or self.angle_degrees is not None:
                raise ValueError("Rectangle classifications cannot contain line fields.")

        return self


class DrawingGeometryClassificationResponse(BaseModel):
    """Deterministic geometry classifications for one drawing page."""

    model_config = ConfigDict(extra="forbid")

    page_number: int = Field(ge=1, le=20)
    geometry_count: int = Field(ge=1, le=5000)
    classifications: list[DrawingGeometryClassification] = Field(
        min_length=1,
        max_length=5000,
    )


class DrawingRegionRequest(BaseModel):
    """Input for detecting enclosed geometric regions."""

    model_config = ConfigDict(extra="forbid")

    page_number: int = Field(ge=1, le=20)
    geometries: list[DrawingGeometryPrimitive] = Field(
        min_length=1,
        max_length=100,
    )
    endpoint_tolerance: float = Field(
        default=1e-6,
        ge=0,
        le=100,
    )


class DrawingEnclosedRegion(BaseModel):
    """One bounded geometric face detected in a drawing."""

    model_config = ConfigDict(extra="forbid")

    region_id: int = Field(ge=0, le=10000)
    geometry_indices: list[int] = Field(
        min_length=1,
        max_length=100,
    )
    vertices: list[tuple[float, float]] = Field(
        min_length=3,
        max_length=10000,
    )
    area: float = Field(gt=0, le=4_000_000_000_000)
    perimeter: float = Field(gt=0, le=8_000_000)


class DrawingRegionResponse(BaseModel):
    """Enclosed geometric regions detected on one drawing page."""

    model_config = ConfigDict(extra="forbid")

    page_number: int = Field(ge=1, le=20)
    geometry_count: int = Field(ge=1, le=100)
    region_count: int = Field(ge=0, le=10000)
    regions: list[DrawingEnclosedRegion] = Field(max_length=10000)
