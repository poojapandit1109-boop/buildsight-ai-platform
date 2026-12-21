"""Coordinate deterministic wall-opening quality checks."""

from pydantic import BaseModel, ConfigDict, Field

from buildsight.ingestion.opening_detector import (
    OpeningDetectionRequest,
    OpeningDetectionResponse,
)
from buildsight.ingestion.wall_axis_consolidator import (
    WallAxisConsolidationResponse,
)
from buildsight.ingestion.wall_opening_association import (
    WallOpeningAssociationRequest,
    WallOpeningAssociationResult,
    associate_wall_openings,
)
from buildsight.ingestion.wall_opening_correction_planner import (
    WallOpeningCorrectionPlan,
    build_wall_opening_correction_plan,
)
from buildsight.ingestion.wall_opening_quality_report import (
    WallOpeningQualityReport,
    build_wall_opening_quality_report,
)
from buildsight.ingestion.wall_opening_validator import (
    WallOpeningValidationRequest,
    WallOpeningValidationResult,
    validate_wall_openings,
)


class WallOpeningPipelineError(ValueError):
    """Raised when the wall-opening pipeline cannot be completed."""


class WallOpeningPipelineRequest(BaseModel):
    """Inputs and bounded tolerances for the quality pipeline."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    wall_axes: WallAxisConsolidationResponse
    opening_request: OpeningDetectionRequest
    opening_response: OpeningDetectionResponse

    maximum_perpendicular_distance: float = Field(
        default=20.0,
        gt=0,
        le=100_000,
    )
    longitudinal_tolerance: float = Field(
        default=10.0,
        ge=0,
        le=100_000,
    )
    minimum_wall_end_clearance: float = Field(
        default=20.0,
        ge=0,
        le=100_000,
    )
    overlap_tolerance: float = Field(
        default=0.0,
        ge=0,
        le=100_000,
    )


class WallOpeningPipelineResult(BaseModel):
    """Preserve all intermediate quality-check results."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    association_result: WallOpeningAssociationResult
    validation_result: WallOpeningValidationResult
    quality_report: WallOpeningQualityReport
    correction_plan: WallOpeningCorrectionPlan


def run_wall_opening_pipeline(
    request: WallOpeningPipelineRequest,
) -> WallOpeningPipelineResult:
    """Associate, validate, report and plan without modifying geometry."""

    try:
        association_result = associate_wall_openings(
            WallOpeningAssociationRequest(
                wall_axes=request.wall_axes,
                opening_request=request.opening_request,
                opening_response=request.opening_response,
                maximum_perpendicular_distance=(request.maximum_perpendicular_distance),
                longitudinal_tolerance=request.longitudinal_tolerance,
            )
        )

        validation_result = validate_wall_openings(
            WallOpeningValidationRequest(
                wall_axes=request.wall_axes,
                opening_request=request.opening_request,
                opening_response=request.opening_response,
                association_result=association_result,
                minimum_wall_end_clearance=(request.minimum_wall_end_clearance),
                overlap_tolerance=request.overlap_tolerance,
            )
        )

        quality_report = build_wall_opening_quality_report(validation_result)

        correction_plan = build_wall_opening_correction_plan(quality_report)

        return WallOpeningPipelineResult(
            association_result=association_result,
            validation_result=validation_result,
            quality_report=quality_report,
            correction_plan=correction_plan,
        )

    except ValueError as exc:
        raise WallOpeningPipelineError(f"Wall-opening pipeline failed: {exc}") from exc
