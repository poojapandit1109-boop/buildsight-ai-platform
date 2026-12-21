from __future__ import annotations

import math
from enum import StrEnum
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

from buildsight.geometry.model_3d import (
    MAX_3D_COORDINATE,
    BuildingElement3D,
    BuildingModel3D,
    Geometry3DUnit,
    Point3D,
)

MAX_SPATIAL_TOLERANCE = MAX_3D_COORDINATE


def _is_finite_number(value: object) -> bool:
    """Return whether a numeric value is finite without leaking overflow."""

    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False

    try:
        return math.isfinite(value)
    except OverflowError:
        return False


class SpatialFindingSeverity(StrEnum):
    """Severity assigned to a spatial validation finding."""

    ERROR = "error"
    WARNING = "warning"
    INFO = "info"


class SpatialFindingCode(StrEnum):
    """Stable machine-readable spatial validation finding identifiers."""

    ELEMENT_OUT_OF_BOUNDS = "element_out_of_bounds"
    POTENTIAL_ELEMENT_OVERLAP = "potential_element_overlap"
    ELEMENT_BOUNDARY_CONTACT = "element_boundary_contact"


class BuildingSpatialBounds(BaseModel):
    """Explicit axis-aligned building boundary in model coordinates."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    minimum: Point3D
    maximum: Point3D

    @model_validator(mode="after")
    def validate_ordered_bounds(self):
        for axis in ("x", "y", "z"):
            if getattr(self.minimum, axis) >= getattr(self.maximum, axis):
                raise ValueError(f"Building maximum {axis} must be greater than minimum {axis}.")

        return self


class ElementBoundingBox3D(BaseModel):
    """Axis-aligned spatial extent calculated from one element's mesh."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    element_id: UUID
    element_name: str = Field(min_length=1, max_length=120)
    minimum: Point3D
    maximum: Point3D

    @model_validator(mode="after")
    def validate_ordered_extents(self):
        for axis in ("x", "y", "z"):
            if getattr(self.minimum, axis) > getattr(self.maximum, axis):
                raise ValueError(f"Bounding box maximum {axis} cannot be less than minimum {axis}.")

        return self


class SpatialValidationFinding(BaseModel):
    """Traceable spatial validation result for one or more elements."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    code: SpatialFindingCode
    severity: SpatialFindingSeverity
    message: str = Field(min_length=1, max_length=500)
    element_ids: tuple[UUID, ...] = Field(min_length=1, max_length=2)


class BuildingSpatialValidationReport(BaseModel):
    """Immutable report containing element extents and spatial findings."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    model_id: UUID
    unit: Geometry3DUnit
    building_bounds: BuildingSpatialBounds
    tolerance: float = Field(ge=0.0, le=MAX_SPATIAL_TOLERANCE)
    element_bounds: tuple[ElementBoundingBox3D, ...]
    findings: tuple[SpatialValidationFinding, ...]

    @field_validator("tolerance", mode="before")
    @classmethod
    def validate_tolerance(cls, value):
        if isinstance(value, bool):
            raise ValueError("Boolean values are not valid spatial tolerances.")

        if not _is_finite_number(value):
            raise ValueError("Spatial tolerance must be a finite number.")

        return value

    @model_validator(mode="after")
    def validate_element_extent_identities(self):
        extent_ids = [extent.element_id for extent in self.element_bounds]

        if len(extent_ids) != len(set(extent_ids)):
            raise ValueError("Element bounding box IDs must be unique.")

        return self

    @property
    def has_errors(self) -> bool:
        return any(finding.severity == SpatialFindingSeverity.ERROR for finding in self.findings)

    @property
    def is_valid(self) -> bool:
        return not self.has_errors


def _calculate_element_bounds(element: BuildingElement3D) -> ElementBoundingBox3D:
    vertices = element.mesh.vertices

    return ElementBoundingBox3D(
        element_id=element.element_id,
        element_name=element.name,
        minimum=Point3D(
            x=min(vertex.x for vertex in vertices),
            y=min(vertex.y for vertex in vertices),
            z=min(vertex.z for vertex in vertices),
        ),
        maximum=Point3D(
            x=max(vertex.x for vertex in vertices),
            y=max(vertex.y for vertex in vertices),
            z=max(vertex.z for vertex in vertices),
        ),
    )


def _is_outside_building_bounds(
    element_bounds: ElementBoundingBox3D,
    building_bounds: BuildingSpatialBounds,
    tolerance: float,
) -> bool:
    for axis in ("x", "y", "z"):
        element_minimum = getattr(element_bounds.minimum, axis)
        element_maximum = getattr(element_bounds.maximum, axis)
        building_minimum = getattr(building_bounds.minimum, axis)
        building_maximum = getattr(building_bounds.maximum, axis)

        if element_minimum < building_minimum - tolerance:
            return True

        if element_maximum > building_maximum + tolerance:
            return True

    return False


def _overlap_depths(
    first: ElementBoundingBox3D,
    second: ElementBoundingBox3D,
) -> tuple[float, float, float]:
    return tuple(
        min(
            getattr(first.maximum, axis),
            getattr(second.maximum, axis),
        )
        - max(
            getattr(first.minimum, axis),
            getattr(second.minimum, axis),
        )
        for axis in ("x", "y", "z")
    )


def _classify_element_pair(
    first: ElementBoundingBox3D,
    second: ElementBoundingBox3D,
    tolerance: float,
) -> SpatialValidationFinding | None:
    depths = _overlap_depths(first, second)

    # A gap larger than tolerance on any axis means the boxes are separate.
    if any(depth < -tolerance for depth in depths):
        return None

    # Positive overlap on all three axes indicates a possible volumetric
    # intersection. This is an AABB warning, not proof of mesh collision.
    if all(depth > tolerance for depth in depths):
        return SpatialValidationFinding(
            code=SpatialFindingCode.POTENTIAL_ELEMENT_OVERLAP,
            severity=SpatialFindingSeverity.WARNING,
            message=(
                "Element bounding boxes overlap with positive volume. "
                "This is a potential collision and requires mesh-level inspection."
            ),
            element_ids=(first.element_id, second.element_id),
        )

    return SpatialValidationFinding(
        code=SpatialFindingCode.ELEMENT_BOUNDARY_CONTACT,
        severity=SpatialFindingSeverity.INFO,
        message=(
            "Element bounding boxes touch, overlap by no more than, or are "
            "separated by no more than the configured spatial tolerance."
        ),
        element_ids=(first.element_id, second.element_id),
    )


def validate_building_spatial(
    model: BuildingModel3D,
    building_bounds: BuildingSpatialBounds,
    tolerance: float = 0.0,
) -> BuildingSpatialValidationReport:
    """Validate element extents and pairwise AABB relationships.

    Building bounds, mesh coordinates, and tolerance must use the same
    coordinate unit as the supplied building model.

    AABB overlap is reported as a potential collision only. Exact mesh
    intersection, containment, and construction-joint semantics are not
    evaluated by this service. The source model is never modified.
    """

    if not isinstance(model, BuildingModel3D):
        raise TypeError("model must be a BuildingModel3D instance.")

    if not isinstance(building_bounds, BuildingSpatialBounds):
        raise TypeError("building_bounds must be a BuildingSpatialBounds instance.")

    if isinstance(tolerance, bool):
        raise ValueError("Boolean values are not valid spatial tolerances.")

    if not _is_finite_number(tolerance):
        raise ValueError("Spatial tolerance must be a finite number.")

    if tolerance < 0 or tolerance > MAX_SPATIAL_TOLERANCE:
        raise ValueError("Spatial tolerance is outside the supported range.")

    element_bounds = tuple(_calculate_element_bounds(element) for element in model.elements)

    findings: list[SpatialValidationFinding] = []

    for extent in element_bounds:
        if _is_outside_building_bounds(
            extent,
            building_bounds,
            tolerance,
        ):
            findings.append(
                SpatialValidationFinding(
                    code=SpatialFindingCode.ELEMENT_OUT_OF_BOUNDS,
                    severity=SpatialFindingSeverity.ERROR,
                    message=(
                        f"Element '{extent.element_name}' extends beyond "
                        "the configured building boundaries."
                    ),
                    element_ids=(extent.element_id,),
                )
            )

    for first_index, first in enumerate(element_bounds):
        for second in element_bounds[first_index + 1 :]:
            finding = _classify_element_pair(
                first,
                second,
                tolerance,
            )

            if finding is not None:
                findings.append(finding)

    return BuildingSpatialValidationReport(
        model_id=model.model_id,
        unit=model.unit,
        building_bounds=building_bounds,
        tolerance=tolerance,
        element_bounds=element_bounds,
        findings=tuple(findings),
    )
