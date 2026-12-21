from __future__ import annotations

import math
from collections import defaultdict
from enum import StrEnum
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

from buildsight.geometry.construction_elements import ConstructionElementType
from buildsight.geometry.model_3d import (
    BuildingElement3D,
    BuildingModel3D,
    Geometry3DUnit,
    Mesh3D,
)

MAX_QUANTITY_VALUE = 1e30


def _is_finite_number(value: object) -> bool:
    """Return whether a value is a finite numeric scalar."""

    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False

    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def _validate_quantity(value: object, label: str) -> float:
    """Validate and normalize a calculated non-negative quantity."""

    if not _is_finite_number(value):
        raise ValueError(f"{label} must be a finite number.")

    result = float(value)

    if result < 0 or result > MAX_QUANTITY_VALUE:
        raise ValueError(f"{label} is outside the supported range.")

    return result


class VolumeStatus(StrEnum):
    """Explains whether a mesh supports a volume calculation."""

    AVAILABLE = "available"
    OPEN_MESH = "open_mesh"
    NON_MANIFOLD = "non_manifold"
    INCONSISTENT_ORIENTATION = "inconsistent_orientation"
    DISCONNECTED = "disconnected"
    ZERO_VOLUME = "zero_volume"


class MeshVolumeResult(BaseModel):
    """Volume calculation result with an explicit topology status."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    volume: float | None = Field(default=None, ge=0.0, allow_inf_nan=False)
    status: VolumeStatus

    @field_validator("volume", mode="before")
    @classmethod
    def validate_volume(cls, value):
        if value is None:
            return value
        return _validate_quantity(value, "Volume")

    @field_validator("status", mode="before")
    @classmethod
    def require_volume_status(cls, value):
        if not isinstance(value, (VolumeStatus, str)):
            raise ValueError("Volume status must be a supported status.")
        return value

    @model_validator(mode="after")
    def validate_status_volume_consistency(self):
        if self.status == VolumeStatus.AVAILABLE:
            if self.volume is None or self.volume <= 0:
                raise ValueError("Available volume results require a positive volume.")
        elif self.volume is not None:
            raise ValueError("Unavailable volume results must not contain a volume.")

        return self


class ElementQuantity(BaseModel):
    """Calculated geometric quantities for one building element."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    element_id: UUID
    source_element_id: UUID | None = None
    element_name: str = Field(min_length=1, max_length=120)
    element_type: ConstructionElementType
    level: str | None = None
    material: str | None = None
    surface_area: float = Field(ge=0.0, allow_inf_nan=False)
    volume: float | None = Field(default=None, ge=0.0, allow_inf_nan=False)
    volume_status: VolumeStatus
    area_unit: str = Field(min_length=1, max_length=16)
    volume_unit: str = Field(min_length=1, max_length=16)

    @field_validator("surface_area", "volume", mode="before")
    @classmethod
    def validate_quantities(cls, value):
        if value is None:
            return value
        return _validate_quantity(value, "Element quantity")

    @model_validator(mode="after")
    def validate_status_volume_consistency(self):
        if self.volume_status == VolumeStatus.AVAILABLE:
            if self.volume is None or self.volume <= 0:
                raise ValueError("Available element volumes must be positive.")
        elif self.volume is not None:
            raise ValueError("Unavailable element volumes must be None.")

        return self


class QuantityAggregate(BaseModel):
    """Geometric quantities grouped by construction type and material."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    element_type: ConstructionElementType
    material: str | None = None
    element_count: int = Field(ge=1)
    surface_area: float = Field(ge=0.0, allow_inf_nan=False)
    volume: float | None = Field(default=None, ge=0.0, allow_inf_nan=False)
    volume_complete: bool
    area_unit: str = Field(min_length=1, max_length=16)
    volume_unit: str = Field(min_length=1, max_length=16)

    @field_validator("surface_area", "volume", mode="before")
    @classmethod
    def validate_quantities(cls, value):
        if value is None:
            return value
        return _validate_quantity(value, "Aggregate quantity")

    @model_validator(mode="after")
    def validate_volume_completeness(self):
        if self.volume_complete != (self.volume is not None):
            raise ValueError("Aggregate volume and volume_complete must be consistent.")

        return self


class QuantityTakeoffReport(BaseModel):
    """Immutable building-level geometric quantity takeoff report."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    model_id: UUID
    building_name: str = Field(min_length=1, max_length=120)
    unit: Geometry3DUnit
    element_quantities: tuple[ElementQuantity, ...]
    aggregates: tuple[QuantityAggregate, ...]
    element_count: int = Field(ge=1)

    @property
    def total_surface_area(self) -> float:
        return math.fsum(item.surface_area for item in self.element_quantities)

    @property
    def total_volume(self) -> float | None:
        if any(item.volume is None for item in self.element_quantities):
            return None

        return math.fsum(item.volume for item in self.element_quantities if item.volume is not None)

    @model_validator(mode="after")
    def validate_element_count(self):
        if self.element_count != len(self.element_quantities):
            raise ValueError("Report element_count must match element_quantities.")

        expected_groups = {}
        for item in self.element_quantities:
            key = (item.element_type, item.material)
            expected_groups.setdefault(key, []).append(item)

        actual_groups = {}
        for aggregate in self.aggregates:
            key = (aggregate.element_type, aggregate.material)

            if key in actual_groups:
                raise ValueError("Report aggregates must have unique type/material groups.")

            actual_groups[key] = aggregate

        if set(actual_groups) != set(expected_groups):
            raise ValueError("Report aggregates must match element type/material groups.")

        for key, items in expected_groups.items():
            aggregate = actual_groups[key]

            expected_area = math.fsum(item.surface_area for item in items)
            if aggregate.element_count != len(items):
                raise ValueError("Aggregate element_count does not match its group.")

            if aggregate.surface_area != expected_area:
                raise ValueError("Aggregate surface_area does not match its elements.")

            volume_complete = all(item.volume is not None for item in items)
            if aggregate.volume_complete != volume_complete:
                raise ValueError("Aggregate volume completeness does not match its elements.")

            expected_volume = None
            if volume_complete:
                expected_volume = math.fsum(
                    item.volume for item in items if item.volume is not None
                )

            if aggregate.volume != expected_volume:
                raise ValueError("Aggregate volume does not match its elements.")

        area_unit, volume_unit = _unit_labels(self.unit)

        for item in self.element_quantities:
            if item.area_unit != area_unit or item.volume_unit != volume_unit:
                raise ValueError("Element quantity units do not match the report unit.")

        for aggregate in self.aggregates:
            if aggregate.area_unit != area_unit or aggregate.volume_unit != volume_unit:
                raise ValueError("Aggregate units do not match the report unit.")

        return self


def _unit_labels(unit: Geometry3DUnit) -> tuple[str, str]:
    if unit == Geometry3DUnit.MILLIMETRES:
        return "mm²", "mm³"

    if unit == Geometry3DUnit.METRES:
        return "m²", "m³"

    raise ValueError("Unsupported geometry unit.")


def calculate_mesh_surface_area(mesh: Mesh3D) -> float:
    """Calculate the sum of triangular face areas in mesh coordinate units.

    This calculation does not require a closed mesh. It does not infer
    thickness, material quantities, or construction dimensions.
    """

    if not isinstance(mesh, Mesh3D):
        raise TypeError("mesh must be a Mesh3D instance.")

    areas = []

    for first_index, second_index, third_index in mesh.faces:
        first = mesh.vertices[first_index]
        second = mesh.vertices[second_index]
        third = mesh.vertices[third_index]

        ab = (
            second.x - first.x,
            second.y - first.y,
            second.z - first.z,
        )
        ac = (
            third.x - first.x,
            third.y - first.y,
            third.z - first.z,
        )

        cross = (
            ab[1] * ac[2] - ab[2] * ac[1],
            ab[2] * ac[0] - ab[0] * ac[2],
            ab[0] * ac[1] - ab[1] * ac[0],
        )

        area = math.hypot(*cross) / 2.0

        if not math.isfinite(area):
            raise ValueError("Mesh surface area calculation produced a non-finite value.")

        areas.append(area)

    return _validate_quantity(math.fsum(areas), "Mesh surface area")


def _inspect_mesh_topology(mesh: Mesh3D) -> VolumeStatus:
    """Check edge incidence, orientation, vertex links, and connectivity."""

    edge_faces: dict[tuple[int, int], list[tuple[int, int]]] = defaultdict(list)

    for face_index, face in enumerate(mesh.faces):
        for start, end in (
            (face[0], face[1]),
            (face[1], face[2]),
            (face[2], face[0]),
        ):
            edge = (min(start, end), max(start, end))
            direction = 1 if start < end else -1
            edge_faces[edge].append((face_index, direction))

    if any(len(uses) > 2 for uses in edge_faces.values()):
        return VolumeStatus.NON_MANIFOLD

    if any(len(uses) == 1 for uses in edge_faces.values()):
        return VolumeStatus.OPEN_MESH

    adjacency: list[set[int]] = [set() for _ in mesh.faces]

    for uses in edge_faces.values():
        (first_face, first_direction), (second_face, second_direction) = uses

        if first_direction == second_direction:
            return VolumeStatus.INCONSISTENT_ORIENTATION

        adjacency[first_face].add(second_face)
        adjacency[second_face].add(first_face)

    # Each vertex link must form exactly one connected cycle.
    # This detects pinched vertices that edge-incidence checks miss.
    vertex_links: dict[int, dict[int, set[int]]] = {}

    for face in mesh.faces:
        first, second, third = face

        for vertex, neighbor_a, neighbor_b in (
            (first, second, third),
            (second, third, first),
            (third, first, second),
        ):
            link = vertex_links.setdefault(vertex, {})
            link.setdefault(neighbor_a, set()).add(neighbor_b)
            link.setdefault(neighbor_b, set()).add(neighbor_a)

    for link in vertex_links.values():
        if any(len(neighbors) != 2 for neighbors in link.values()):
            return VolumeStatus.NON_MANIFOLD

        start_vertex = next(iter(link))
        link_visited = {start_vertex}
        link_pending = [start_vertex]

        while link_pending:
            current = link_pending.pop()

            for neighbor in link[current]:
                if neighbor not in link_visited:
                    link_visited.add(neighbor)
                    link_pending.append(neighbor)

        if len(link_visited) != len(link):
            return VolumeStatus.NON_MANIFOLD

    visited = {0}
    pending = [0]

    while pending:
        current = pending.pop()

        for neighbor in adjacency[current]:
            if neighbor not in visited:
                visited.add(neighbor)
                pending.append(neighbor)

    if len(visited) != len(mesh.faces):
        return VolumeStatus.DISCONNECTED

    return VolumeStatus.AVAILABLE


def calculate_mesh_volume(mesh: Mesh3D) -> MeshVolumeResult:
    """Calculate enclosed mesh volume when topology supports the calculation.

    Every undirected edge must belong to exactly two faces. Shared edges
    must have opposite face directions, each vertex link must form one
    connected cycle, and the face graph must be connected. Disconnected
    shells are rejected rather than combined.

    The calculation uses signed tetrahedral volumes relative to the first
    mesh vertex to reduce translation-related numerical error.

    This is a topological check, not a geometric self-intersection test.
    """

    if not isinstance(mesh, Mesh3D):
        raise TypeError("mesh must be a Mesh3D instance.")

    topology_status = _inspect_mesh_topology(mesh)

    if topology_status != VolumeStatus.AVAILABLE:
        return MeshVolumeResult(
            volume=None,
            status=topology_status,
        )

    origin = mesh.vertices[0]
    contributions = []

    for first_index, second_index, third_index in mesh.faces:
        first = mesh.vertices[first_index]
        second = mesh.vertices[second_index]
        third = mesh.vertices[third_index]

        a = (
            first.x - origin.x,
            first.y - origin.y,
            first.z - origin.z,
        )
        b = (
            second.x - origin.x,
            second.y - origin.y,
            second.z - origin.z,
        )
        c = (
            third.x - origin.x,
            third.y - origin.y,
            third.z - origin.z,
        )

        cross = (
            b[1] * c[2] - b[2] * c[1],
            b[2] * c[0] - b[0] * c[2],
            b[0] * c[1] - b[1] * c[0],
        )

        contribution = (a[0] * cross[0] + a[1] * cross[1] + a[2] * cross[2]) / 6.0

        if not math.isfinite(contribution):
            raise ValueError("Mesh volume calculation produced a non-finite value.")

        contributions.append(contribution)

    signed_volume = math.fsum(contributions)

    if not math.isfinite(signed_volume):
        raise ValueError("Mesh volume calculation produced a non-finite value.")

    volume = abs(signed_volume)

    if volume == 0.0:
        return MeshVolumeResult(
            volume=None,
            status=VolumeStatus.ZERO_VOLUME,
        )

    return MeshVolumeResult(
        volume=_validate_quantity(volume, "Mesh volume"),
        status=VolumeStatus.AVAILABLE,
    )


def _calculate_element_quantity(
    element: BuildingElement3D,
    area_unit: str,
    volume_unit: str,
) -> ElementQuantity:
    surface_area = calculate_mesh_surface_area(element.mesh)
    volume_result = calculate_mesh_volume(element.mesh)

    return ElementQuantity(
        element_id=element.element_id,
        source_element_id=element.source_element_id,
        element_name=element.name,
        element_type=element.element_type,
        level=element.level,
        material=element.material,
        surface_area=surface_area,
        volume=volume_result.volume,
        volume_status=volume_result.status,
        area_unit=area_unit,
        volume_unit=volume_unit,
    )


def _build_aggregates(
    quantities: tuple[ElementQuantity, ...],
    area_unit: str,
    volume_unit: str,
) -> tuple[QuantityAggregate, ...]:
    grouped: dict[
        tuple[ConstructionElementType, str | None],
        list[ElementQuantity],
    ] = {}

    for item in quantities:
        key = (item.element_type, item.material)
        grouped.setdefault(key, []).append(item)

    aggregates = []

    for (element_type, material), items in grouped.items():
        surface_area = _validate_quantity(
            math.fsum(item.surface_area for item in items),
            "Aggregate surface area",
        )

        volume_complete = all(item.volume is not None for item in items)

        volume = None
        if volume_complete:
            volume = _validate_quantity(
                math.fsum(item.volume for item in items if item.volume is not None),
                "Aggregate volume",
            )

        aggregates.append(
            QuantityAggregate(
                element_type=element_type,
                material=material,
                element_count=len(items),
                surface_area=surface_area,
                volume=volume,
                volume_complete=volume_complete,
                area_unit=area_unit,
                volume_unit=volume_unit,
            )
        )

    return tuple(aggregates)


def calculate_quantity_takeoff(
    model: BuildingModel3D,
) -> QuantityTakeoffReport:
    """Calculate deterministic geometric quantities for a building model.

    All values remain in the model's explicitly declared coordinate unit.
    Surface area is reported in squared units and volume in cubed units.

    Volume is unavailable for open, non-manifold, inconsistently oriented,
    disconnected, or zero-volume meshes. No missing dimensions, thickness,
    material density, waste, or cost values are inferred.

    The source building model and its meshes are never modified.
    """

    if not isinstance(model, BuildingModel3D):
        raise TypeError("model must be a BuildingModel3D instance.")

    area_unit, volume_unit = _unit_labels(model.unit)

    quantities = tuple(
        _calculate_element_quantity(
            element,
            area_unit,
            volume_unit,
        )
        for element in model.elements
    )

    aggregates = _build_aggregates(
        quantities,
        area_unit,
        volume_unit,
    )

    return QuantityTakeoffReport(
        model_id=model.model_id,
        building_name=model.name,
        unit=model.unit,
        element_quantities=quantities,
        aggregates=aggregates,
        element_count=len(quantities),
    )
