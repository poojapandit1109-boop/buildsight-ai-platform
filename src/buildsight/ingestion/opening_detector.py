"""Conservative geometric detection of door and window opening candidates."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from buildsight.ingestion.schemas import DrawingGeometryPrimitive

MAX_OPENING_GEOMETRIES = 300


class OpeningDetectionRequest(BaseModel):
    """Bounded drawing geometry and configurable classification ranges."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    page_number: int = Field(ge=1, le=20)
    geometries: tuple[DrawingGeometryPrimitive, ...] = Field(
        min_length=1,
        max_length=MAX_OPENING_GEOMETRIES,
    )

    minimum_opening_area: float = Field(default=1.0, gt=0, le=1_000_000_000_000)

    door_min_width: float = Field(gt=0, le=2_000_000)
    door_max_width: float = Field(gt=0, le=2_000_000)
    door_min_height: float = Field(gt=0, le=2_000_000)
    door_max_height: float = Field(gt=0, le=2_000_000)

    window_min_width: float = Field(gt=0, le=2_000_000)
    window_max_width: float = Field(gt=0, le=2_000_000)
    window_min_height: float = Field(gt=0, le=2_000_000)
    window_max_height: float = Field(gt=0, le=2_000_000)

    @model_validator(mode="after")
    def validate_dimension_ranges(self):
        """Ensure every configured dimension range is ordered."""

        ranges = (
            (self.door_min_width, self.door_max_width),
            (self.door_min_height, self.door_max_height),
            (self.window_min_width, self.window_max_width),
            (self.window_min_height, self.window_max_height),
        )

        if any(minimum > maximum for minimum, maximum in ranges):
            raise ValueError("Opening dimension minimums must not exceed maximums.")

        return self


class OpeningCandidate(BaseModel):
    """One geometric opening candidate, not a confirmed building component."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    geometry_index: int = Field(ge=0, le=MAX_OPENING_GEOMETRIES - 1)
    candidate_type: Literal[
        "door_candidate",
        "window_candidate",
        "unclassified_opening_candidate",
    ]
    width: float = Field(gt=0, le=2_000_000)
    height: float = Field(gt=0, le=2_000_000)
    area: float = Field(gt=0, le=4_000_000_000_000)
    evidence: tuple[str, ...] = Field(min_length=1, max_length=5)


class OpeningDetectionResponse(BaseModel):
    """Opening candidates detected on one drawing page."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    page_number: int = Field(ge=1, le=20)
    geometry_count: int = Field(ge=1, le=MAX_OPENING_GEOMETRIES)
    candidate_count: int = Field(ge=0, le=MAX_OPENING_GEOMETRIES)
    candidates: tuple[OpeningCandidate, ...] = Field(
        max_length=MAX_OPENING_GEOMETRIES,
    )


def detect_openings(
    request: OpeningDetectionRequest,
) -> OpeningDetectionResponse:
    """Detect rectangle-based opening candidates using configured dimensions.

    Coordinates and configured ranges must use the same drawing unit.
    This service does not infer real-world scale, detect rotated rectangles,
    or confirm that a candidate represents an actual door or window.
    """

    candidates = []

    for index, geometry in enumerate(request.geometries):
        if geometry.geometry_type != "rectangle":
            continue

        width = geometry.x2 - geometry.x1
        height = geometry.y2 - geometry.y1
        area = width * height

        if area < request.minimum_opening_area:
            continue

        matches_door = (
            request.door_min_width <= width <= request.door_max_width
            and request.door_min_height <= height <= request.door_max_height
        )

        matches_window = (
            request.window_min_width <= width <= request.window_max_width
            and request.window_min_height <= height <= request.window_max_height
        )

        evidence = [
            "rectangle_geometry",
            "minimum_area_met",
        ]

        if matches_door and not matches_window:
            candidate_type = "door_candidate"
            evidence.append("matches_configured_door_dimensions")
        elif matches_window and not matches_door:
            candidate_type = "window_candidate"
            evidence.append("matches_configured_window_dimensions")
        else:
            candidate_type = "unclassified_opening_candidate"

            if matches_door and matches_window:
                evidence.append("matches_multiple_dimension_rules")
            else:
                evidence.append("no_unique_dimension_rule_match")

        candidates.append(
            OpeningCandidate(
                geometry_index=index,
                candidate_type=candidate_type,
                width=width,
                height=height,
                area=area,
                evidence=tuple(evidence),
            )
        )

    return OpeningDetectionResponse(
        page_number=request.page_number,
        geometry_count=len(request.geometries),
        candidate_count=len(candidates),
        candidates=tuple(candidates),
    )
