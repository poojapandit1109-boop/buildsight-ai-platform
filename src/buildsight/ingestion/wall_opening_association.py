"""Associate geometric opening candidates with nearby wall-axis candidates."""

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

MAX_WALL_OPENING_ASSOCIATIONS = 300


class WallOpeningAssociationError(ValueError):
    """Raised when wall-opening association cannot be completed."""


class WallOpeningAssociationRequest(BaseModel):
    """Validated inputs and geometric tolerances for wall-opening association."""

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


class WallOpeningAssociation(BaseModel):
    """Association result for one opening candidate."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    opening_geometry_index: int = Field(ge=0, le=299)
    candidate_type: Literal[
        "door_candidate",
        "window_candidate",
        "unclassified_opening_candidate",
    ]
    status: Literal["associated", "ambiguous", "unassociated"]
    wall_candidate_indices: tuple[int, ...] = Field(
        max_length=300,
    )
    minimum_perpendicular_distance: float | None = Field(
        default=None,
        ge=0,
        le=2_000_000,
    )

    @model_validator(mode="after")
    def validate_association_status(self):
        """Keep association status consistent with matching wall indices."""

        indices = self.wall_candidate_indices

        if len(indices) != len(set(indices)):
            raise ValueError("Wall candidate indices must be unique.")

        if any(index < 0 or index >= MAX_WALL_OPENING_ASSOCIATIONS for index in indices):
            raise ValueError("Wall candidate indices are outside the supported range.")

        if self.status == "associated" and len(indices) != 1:
            raise ValueError("Associated results must reference exactly one wall.")

        if self.status == "ambiguous" and len(indices) < 2:
            raise ValueError("Ambiguous results must reference multiple walls.")

        if self.status == "unassociated" and indices:
            raise ValueError("Unassociated results cannot reference wall candidates.")

        if self.status == "unassociated" and self.minimum_perpendicular_distance is not None:
            raise ValueError("Unassociated results cannot have a matching distance.")

        if self.status != "unassociated" and self.minimum_perpendicular_distance is None:
            raise ValueError("Associated results must include a matching distance.")

        return self


class WallOpeningAssociationResult(BaseModel):
    """Wall-opening association results for one drawing page."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    page_number: int = Field(ge=1, le=20)
    opening_count: int = Field(ge=0, le=MAX_WALL_OPENING_ASSOCIATIONS)
    association_count: int = Field(ge=0, le=MAX_WALL_OPENING_ASSOCIATIONS)
    associated_count: int = Field(ge=0, le=MAX_WALL_OPENING_ASSOCIATIONS)
    ambiguous_count: int = Field(ge=0, le=MAX_WALL_OPENING_ASSOCIATIONS)
    unassociated_count: int = Field(ge=0, le=MAX_WALL_OPENING_ASSOCIATIONS)
    associations: tuple[WallOpeningAssociation, ...] = Field(
        max_length=MAX_WALL_OPENING_ASSOCIATIONS,
    )

    @model_validator(mode="after")
    def validate_result_counts(self):
        """Keep summary counts consistent with the returned associations."""

        if self.opening_count != self.association_count:
            raise ValueError("Opening count must match association count.")

        if self.association_count != len(self.associations):
            raise ValueError("Association count must match returned associations.")

        if (
            self.associated_count + self.ambiguous_count + self.unassociated_count
            != self.association_count
        ):
            raise ValueError("Association status counts must sum to association count.")

        return self


def _opening_center(
    x1: float,
    y1: float,
    x2: float,
    y2: float,
) -> tuple[float, float]:
    """Return the center of an axis-aligned opening rectangle."""

    return (x1 + x2) / 2.0, (y1 + y2) / 2.0


def _wall_distance_and_position(
    point_x: float,
    point_y: float,
    x1: float,
    y1: float,
    x2: float,
    y2: float,
) -> tuple[float, float]:
    """Return perpendicular distance and projected distance along a wall axis."""

    dx = x2 - x1
    dy = y2 - y1
    length = hypot(dx, dy)

    if length <= 0:
        raise WallOpeningAssociationError("Wall-axis candidate has zero length.")

    unit_x = dx / length
    unit_y = dy / length

    offset_x = point_x - x1
    offset_y = point_y - y1

    projected_distance = offset_x * unit_x + offset_y * unit_y
    perpendicular_distance = abs(unit_x * offset_y - unit_y * offset_x)

    return perpendicular_distance, projected_distance


def associate_wall_openings(
    request: WallOpeningAssociationRequest,
) -> WallOpeningAssociationResult:
    """Associate opening centers with geometrically compatible wall axes.

    The service uses the original axis-aligned opening rectangles to recover
    their centers. A match requires both perpendicular proximity and a
    projected position within the finite wall-axis segment, with tolerance.

    Results describe geometric association only. They do not confirm that
    an opening is physically embedded in a wall.
    """

    wall_axes = request.wall_axes
    opening_request = request.opening_request
    opening_response = request.opening_response

    if wall_axes.page_number != opening_request.page_number:
        raise WallOpeningAssociationError(
            "Wall axes and opening request must refer to the same page."
        )

    if opening_response.page_number != opening_request.page_number:
        raise WallOpeningAssociationError(
            "Opening response and opening request must refer to the same page."
        )

    if wall_axes.candidate_count != len(wall_axes.candidates):
        raise WallOpeningAssociationError(
            "Wall-axis candidate count does not match its candidate collection."
        )

    if opening_response.candidate_count != len(opening_response.candidates):
        raise WallOpeningAssociationError(
            "Opening candidate count does not match its candidate collection."
        )

    if opening_response.geometry_count != len(opening_request.geometries):
        raise WallOpeningAssociationError(
            "Opening response geometry count does not match the original request."
        )

    if opening_response.candidate_count > MAX_WALL_OPENING_ASSOCIATIONS:
        raise WallOpeningAssociationError("Opening candidate count exceeds the limit.")

    # Validate every wall, including when the page has no opening candidates.
    for wall in wall_axes.candidates:
        wall_length = hypot(wall.x2 - wall.x1, wall.y2 - wall.y1)

        if wall_length <= 0 or not isclose(
            wall.length,
            wall_length,
            rel_tol=1e-9,
            abs_tol=1e-9,
        ):
            raise WallOpeningAssociationError(
                "Wall-axis length does not match its endpoint coordinates."
            )

    associations = []

    for opening in opening_response.candidates:
        geometry_index = opening.geometry_index

        if geometry_index >= len(opening_request.geometries):
            raise WallOpeningAssociationError(
                "Opening candidate references a missing source geometry."
            )

        geometry = opening_request.geometries[geometry_index]

        if geometry.geometry_type != "rectangle":
            raise WallOpeningAssociationError(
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
            raise WallOpeningAssociationError(
                "Opening candidate dimensions do not match its source geometry."
            )

        center_x, center_y = _opening_center(
            geometry.x1,
            geometry.y1,
            geometry.x2,
            geometry.y2,
        )

        matching_wall_indices = []
        matching_distances = []

        for wall_index, wall in enumerate(wall_axes.candidates):
            wall_length = hypot(wall.x2 - wall.x1, wall.y2 - wall.y1)

            perpendicular_distance, projected_distance = _wall_distance_and_position(
                center_x,
                center_y,
                wall.x1,
                wall.y1,
                wall.x2,
                wall.y2,
            )

            if perpendicular_distance > request.maximum_perpendicular_distance:
                continue

            if (
                projected_distance < -request.longitudinal_tolerance
                or projected_distance > wall_length + request.longitudinal_tolerance
            ):
                continue

            matching_wall_indices.append(wall_index)
            matching_distances.append(perpendicular_distance)

        if len(matching_wall_indices) == 1:
            status = "associated"
        elif len(matching_wall_indices) > 1:
            status = "ambiguous"
        else:
            status = "unassociated"

        associations.append(
            WallOpeningAssociation(
                opening_geometry_index=geometry_index,
                candidate_type=opening.candidate_type,
                status=status,
                wall_candidate_indices=tuple(matching_wall_indices),
                minimum_perpendicular_distance=(
                    min(matching_distances) if matching_distances else None
                ),
            )
        )

    associated_count = sum(item.status == "associated" for item in associations)
    ambiguous_count = sum(item.status == "ambiguous" for item in associations)
    unassociated_count = sum(item.status == "unassociated" for item in associations)

    return WallOpeningAssociationResult(
        page_number=opening_request.page_number,
        opening_count=len(associations),
        association_count=len(associations),
        associated_count=associated_count,
        ambiguous_count=ambiguous_count,
        unassociated_count=unassociated_count,
        associations=tuple(associations),
    )
