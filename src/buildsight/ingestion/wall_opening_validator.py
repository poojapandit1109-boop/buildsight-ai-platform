"""Geometric validation of wall-opening associations."""

from __future__ import annotations

from math import hypot, isclose
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from buildsight.ingestion.opening_detector import (
    OpeningDetectionRequest,
    OpeningDetectionResponse,
)
from buildsight.ingestion.wall_axis_consolidator import (
    WallAxisConsolidationResponse,
)
from buildsight.ingestion.wall_opening_association import (
    WallOpeningAssociationResult,
)

MAX_WALL_OPENING_VALIDATIONS = 300


class WallOpeningValidationError(ValueError):
    """Raised when wall-opening validation cannot be completed."""


class WallOpeningValidationRequest(BaseModel):
    """Bounded inputs and tolerances for opening validation."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    wall_axes: WallAxisConsolidationResponse
    opening_request: OpeningDetectionRequest
    opening_response: OpeningDetectionResponse
    association_result: WallOpeningAssociationResult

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


class WallOpeningValidationFinding(BaseModel):
    """One geometric issue requiring attention."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    opening_geometry_index: int = Field(
        ge=0,
        le=MAX_WALL_OPENING_VALIDATIONS - 1,
    )
    wall_candidate_index: int | None = Field(
        default=None,
        ge=0,
        le=MAX_WALL_OPENING_VALIDATIONS - 1,
    )
    issue: Literal[
        "ambiguous_association",
        "unassociated_opening",
        "insufficient_wall_end_clearance",
        "overlapping_openings",
    ]
    related_opening_geometry_indices: tuple[int, ...] = Field(
        default=(),
        max_length=MAX_WALL_OPENING_VALIDATIONS,
    )
    measured_value: float | None = None


class WallOpeningValidationResult(BaseModel):
    """Deterministic validation findings for one drawing page."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    page_number: int = Field(ge=1, le=20)
    opening_count: int = Field(
        ge=0,
        le=MAX_WALL_OPENING_VALIDATIONS,
    )
    finding_count: int = Field(
        ge=0,
        le=MAX_WALL_OPENING_VALIDATIONS * 4,
    )
    ambiguous_count: int = Field(ge=0, le=MAX_WALL_OPENING_VALIDATIONS)
    unassociated_count: int = Field(ge=0, le=MAX_WALL_OPENING_VALIDATIONS)
    insufficient_clearance_count: int = Field(
        ge=0,
        le=MAX_WALL_OPENING_VALIDATIONS,
    )
    overlap_count: int = Field(ge=0, le=MAX_WALL_OPENING_VALIDATIONS)
    findings: tuple[WallOpeningValidationFinding, ...] = Field(
        max_length=MAX_WALL_OPENING_VALIDATIONS * 4,
    )

    @model_validator(mode="after")
    def validate_summary_counts(self):
        """Ensure summary counts match the returned findings."""

        if self.finding_count != len(self.findings):
            raise ValueError("Finding count must match returned findings.")

        expected_counts = {
            "ambiguous_association": self.ambiguous_count,
            "unassociated_opening": self.unassociated_count,
            "insufficient_wall_end_clearance": self.insufficient_clearance_count,
            "overlapping_openings": self.overlap_count,
        }

        for issue, expected in expected_counts.items():
            actual = sum(finding.issue == issue for finding in self.findings)

            if actual != expected:
                raise ValueError(f"Summary count for {issue} does not match findings.")

        return self


def _projected_opening_interval(
    geometry,
    wall,
) -> tuple[float, float]:
    """Project all four opening corners onto a finite wall-axis direction."""

    dx = wall.x2 - wall.x1
    dy = wall.y2 - wall.y1
    wall_length = hypot(dx, dy)

    if wall_length <= 0:
        raise WallOpeningValidationError("Wall-axis candidate has zero length.")

    unit_x = dx / wall_length
    unit_y = dy / wall_length

    corners = (
        (geometry.x1, geometry.y1),
        (geometry.x1, geometry.y2),
        (geometry.x2, geometry.y1),
        (geometry.x2, geometry.y2),
    )

    projections = tuple((x - wall.x1) * unit_x + (y - wall.y1) * unit_y for x, y in corners)

    return min(projections), max(projections)


def validate_wall_openings(
    request: WallOpeningValidationRequest,
) -> WallOpeningValidationResult:
    """Find suspicious wall-opening associations without changing geometry.

    All measurements use the coordinate unit of the input drawing.
    Wall-end clearance and overlap are evaluated along each associated
    finite wall-axis segment.

    Ambiguous and unassociated openings are reported for review.
    The service does not move, remove, resize, or reclassify geometry.
    """

    wall_axes = request.wall_axes
    opening_request = request.opening_request
    opening_response = request.opening_response
    association_result = request.association_result

    page_number = opening_request.page_number

    if wall_axes.page_number != page_number:
        raise WallOpeningValidationError(
            "Wall axes and opening request must refer to the same page."
        )

    if opening_response.page_number != page_number:
        raise WallOpeningValidationError(
            "Opening response and opening request must refer to the same page."
        )

    if association_result.page_number != page_number:
        raise WallOpeningValidationError(
            "Association result and opening request must refer to the same page."
        )

    if wall_axes.candidate_count != len(wall_axes.candidates):
        raise WallOpeningValidationError("Wall-axis candidate count does not match its collection.")

    if opening_response.geometry_count != len(opening_request.geometries):
        raise WallOpeningValidationError(
            "Opening response geometry count does not match its request."
        )

    if opening_response.candidate_count != len(opening_response.candidates):
        raise WallOpeningValidationError("Opening candidate count does not match its collection.")

    if association_result.opening_count != opening_response.candidate_count:
        raise WallOpeningValidationError(
            "Association opening count does not match detected openings."
        )

    if association_result.association_count != len(association_result.associations):
        raise WallOpeningValidationError("Association count does not match returned associations.")

    if association_result.association_count != opening_response.candidate_count:
        raise WallOpeningValidationError(
            "Every opening candidate must have exactly one association result."
        )

    actual_associated_count = sum(
        item.status == "associated" for item in association_result.associations
    )
    actual_ambiguous_count = sum(
        item.status == "ambiguous" for item in association_result.associations
    )
    actual_unassociated_count = sum(
        item.status == "unassociated" for item in association_result.associations
    )

    if (
        association_result.associated_count != actual_associated_count
        or association_result.ambiguous_count != actual_ambiguous_count
        or association_result.unassociated_count != actual_unassociated_count
    ):
        raise WallOpeningValidationError(
            "Association summary counts do not match association statuses."
        )

    if opening_response.candidate_count > MAX_WALL_OPENING_VALIDATIONS:
        raise WallOpeningValidationError("Opening candidate count exceeds the validation limit.")

    for wall in wall_axes.candidates:
        actual_length = hypot(
            wall.x2 - wall.x1,
            wall.y2 - wall.y1,
        )

        if actual_length <= 0 or not isclose(
            wall.length,
            actual_length,
            rel_tol=1e-9,
            abs_tol=1e-9,
        ):
            raise WallOpeningValidationError(
                "Wall-axis length does not match its endpoint coordinates."
            )

    for opening in opening_response.candidates:
        if opening.geometry_index < 0 or opening.geometry_index >= len(opening_request.geometries):
            raise WallOpeningValidationError(
                "Opening candidate references a missing source geometry."
            )

    openings_by_index = {opening.geometry_index: opening for opening in opening_response.candidates}

    if len(openings_by_index) != len(opening_response.candidates):
        raise WallOpeningValidationError("Opening candidates contain duplicate geometry indices.")

    associations_by_index = {}

    for association in association_result.associations:
        index = association.opening_geometry_index

        if index not in openings_by_index:
            raise WallOpeningValidationError("Association references an unknown opening candidate.")

        if index in associations_by_index:
            raise WallOpeningValidationError(
                "Multiple association results reference the same opening."
            )

        opening = openings_by_index[index]

        if association.candidate_type != opening.candidate_type:
            raise WallOpeningValidationError(
                "Association candidate type does not match its opening."
            )

        if association.status == "associated" and len(association.wall_candidate_indices) != 1:
            raise WallOpeningValidationError("Associated opening must reference exactly one wall.")

        if association.status == "ambiguous" and len(association.wall_candidate_indices) < 2:
            raise WallOpeningValidationError("Ambiguous opening must reference multiple walls.")

        if association.status == "unassociated" and association.wall_candidate_indices:
            raise WallOpeningValidationError("Unassociated opening must not reference a wall.")

        for wall_index in association.wall_candidate_indices:
            if wall_index < 0 or wall_index >= len(wall_axes.candidates):
                raise WallOpeningValidationError("Association references a missing wall candidate.")

        associations_by_index[index] = association

    if set(associations_by_index) != set(openings_by_index):
        raise WallOpeningValidationError(
            "Association results do not cover every opening candidate."
        )

    findings = []

    # Each entry contains the projected interval of one uniquely associated
    # opening, grouped by its wall candidate index.
    intervals_by_wall: dict[int, list[tuple[int, float, float]]] = {}

    for geometry_index, opening in openings_by_index.items():
        geometry = opening_request.geometries[geometry_index]

        if geometry.geometry_type != "rectangle":
            raise WallOpeningValidationError(
                "Opening candidate source geometry must be a rectangle."
            )

        expected_width = geometry.x2 - geometry.x1
        expected_height = geometry.y2 - geometry.y1
        expected_area = expected_width * expected_height

        if (
            not isclose(opening.width, expected_width, rel_tol=1e-9, abs_tol=1e-9)
            or not isclose(opening.height, expected_height, rel_tol=1e-9, abs_tol=1e-9)
            or not isclose(opening.area, expected_area, rel_tol=1e-9, abs_tol=1e-9)
        ):
            raise WallOpeningValidationError("Opening dimensions do not match source geometry.")

        association = associations_by_index[geometry_index]

        if association.status == "ambiguous":
            findings.append(
                WallOpeningValidationFinding(
                    opening_geometry_index=geometry_index,
                    issue="ambiguous_association",
                    related_opening_geometry_indices=(),
                )
            )
            continue

        if association.status == "unassociated":
            findings.append(
                WallOpeningValidationFinding(
                    opening_geometry_index=geometry_index,
                    issue="unassociated_opening",
                    related_opening_geometry_indices=(),
                )
            )
            continue

        wall_index = association.wall_candidate_indices[0]
        wall = wall_axes.candidates[wall_index]

        start, end = _projected_opening_interval(geometry, wall)
        wall_length = hypot(
            wall.x2 - wall.x1,
            wall.y2 - wall.y1,
        )

        start_clearance = start
        end_clearance = wall_length - end
        minimum_clearance = min(start_clearance, end_clearance)

        if minimum_clearance < request.minimum_wall_end_clearance:
            findings.append(
                WallOpeningValidationFinding(
                    opening_geometry_index=geometry_index,
                    wall_candidate_index=wall_index,
                    issue="insufficient_wall_end_clearance",
                    measured_value=minimum_clearance,
                )
            )

        intervals_by_wall.setdefault(wall_index, []).append((geometry_index, start, end))

    # Compare opening intervals on each wall. A pair is overlapping only
    # when its shared projected length exceeds the configured tolerance.
    for wall_index, intervals in intervals_by_wall.items():
        intervals.sort(key=lambda item: (item[1], item[2], item[0]))

        overlapping_indices: dict[int, set[int]] = {}

        for first_index in range(len(intervals)):
            first_geometry_index, first_start, first_end = intervals[first_index]

            for second_index in range(first_index + 1, len(intervals)):
                second_geometry_index, second_start, second_end = intervals[second_index]

                overlap_length = min(first_end, second_end) - max(
                    first_start,
                    second_start,
                )

                if overlap_length <= request.overlap_tolerance:
                    continue

                first_geometry = opening_request.geometries[first_geometry_index]
                second_geometry = opening_request.geometries[second_geometry_index]

                intersection_width = min(
                    first_geometry.x2,
                    second_geometry.x2,
                ) - max(
                    first_geometry.x1,
                    second_geometry.x1,
                )
                intersection_height = min(
                    first_geometry.y2,
                    second_geometry.y2,
                ) - max(
                    first_geometry.y1,
                    second_geometry.y1,
                )

                if intersection_width <= 0 or intersection_height <= 0:
                    continue

                overlapping_indices.setdefault(
                    first_geometry_index,
                    set(),
                ).add(second_geometry_index)

                overlapping_indices.setdefault(
                    second_geometry_index,
                    set(),
                ).add(first_geometry_index)

        for geometry_index in sorted(overlapping_indices):
            findings.append(
                WallOpeningValidationFinding(
                    opening_geometry_index=geometry_index,
                    wall_candidate_index=wall_index,
                    issue="overlapping_openings",
                    related_opening_geometry_indices=tuple(
                        sorted(overlapping_indices[geometry_index])
                    ),
                )
            )

    findings.sort(
        key=lambda finding: (
            finding.opening_geometry_index,
            finding.issue,
            finding.wall_candidate_index if finding.wall_candidate_index is not None else -1,
        )
    )

    ambiguous_count = sum(finding.issue == "ambiguous_association" for finding in findings)
    unassociated_count = sum(finding.issue == "unassociated_opening" for finding in findings)
    clearance_count = sum(
        finding.issue == "insufficient_wall_end_clearance" for finding in findings
    )
    overlap_count = sum(finding.issue == "overlapping_openings" for finding in findings)

    return WallOpeningValidationResult(
        page_number=page_number,
        opening_count=len(openings_by_index),
        finding_count=len(findings),
        ambiguous_count=ambiguous_count,
        unassociated_count=unassociated_count,
        insufficient_clearance_count=clearance_count,
        overlap_count=overlap_count,
        findings=tuple(findings),
    )
