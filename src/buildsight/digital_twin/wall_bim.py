from __future__ import annotations

from math import hypot, isfinite
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from buildsight.geometry.construction_elements import (
    ConstructionElement,
    ConstructionElementType,
)
from buildsight.geometry.model_3d import (
    BuildingElement3D,
    Geometry3DUnit,
    Mesh3D,
    Point3D,
)
from buildsight.ingestion.schemas import DrawingGeometryPrimitive

MAX_WALL_DIMENSION = 1_000_000.0
MAX_SCALE_FACTOR = 1_000_000.0


class WallBIMGenerationRequest(BaseModel):
    """Explicit inputs required to convert one drawing wall axis into a 3D wall."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    source_element: ConstructionElement
    source_geometry: DrawingGeometryPrimitive

    unit: Geometry3DUnit
    thickness: float = Field(gt=0, le=MAX_WALL_DIMENSION, allow_inf_nan=False)
    height: float = Field(gt=0, le=MAX_WALL_DIMENSION, allow_inf_nan=False)
    base_elevation: float = Field(
        ge=-MAX_WALL_DIMENSION,
        le=MAX_WALL_DIMENSION,
        allow_inf_nan=False,
    )

    model_units_per_drawing_unit: float = Field(
        gt=0,
        le=MAX_SCALE_FACTOR,
        allow_inf_nan=False,
    )

    @field_validator(
        "thickness",
        "height",
        "base_elevation",
        "model_units_per_drawing_unit",
        mode="before",
    )
    @classmethod
    def reject_boolean_numeric_values(cls, value):
        if isinstance(value, bool):
            raise ValueError("Boolean values are not valid BIM dimensions or scale values.")
        return value

    @model_validator(mode="after")
    def validate_source_geometry(self):
        if self.source_element.element_type != ConstructionElementType.WALL:
            raise ValueError("BIM wall generation requires a WALL construction element.")

        if self.source_element.geometry_type.value != "line":
            raise ValueError("BIM wall generation requires a line-based construction element.")

        if self.source_geometry.geometry_type != "line":
            raise ValueError("Source drawing geometry must be a line.")

        return self


class WallBIMGenerationResult(BaseModel):
    """Generated BIM wall with source drawing traceability."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    building_element: BuildingElement3D
    source_element_id: UUID
    unit: Geometry3DUnit
    source_page_number: int = Field(ge=1, le=20)
    source_geometry_index: int = Field(ge=0, le=4999)
    model_units_per_drawing_unit: float = Field(gt=0, allow_inf_nan=False)


def generate_wall_bim_element(
    request: WallBIMGenerationRequest,
) -> WallBIMGenerationResult:
    """Generate a closed rectangular-prism wall mesh from an explicit wall axis.

    The source line is converted using the explicitly supplied scale factor.
    Thickness, height, and base elevation are already expressed in the target
    model unit. No architectural dimensions are inferred.

    The resulting mesh has eight vertices and twelve triangular faces.
    """

    if not isinstance(request, WallBIMGenerationRequest):
        raise TypeError("request must be a WallBIMGenerationRequest.")

    element = request.source_element
    geometry = request.source_geometry

    start_x = geometry.x1 * request.model_units_per_drawing_unit
    start_y = geometry.y1 * request.model_units_per_drawing_unit
    end_x = geometry.x2 * request.model_units_per_drawing_unit
    end_y = geometry.y2 * request.model_units_per_drawing_unit

    dx = end_x - start_x
    dy = end_y - start_y
    length = hypot(dx, dy)

    if not isfinite(length) or length <= 0:
        raise ValueError("Scaled wall axis must have a finite, positive length.")

    half_thickness = request.thickness / 2.0
    normal_x = -dy / length * half_thickness
    normal_y = dx / length * half_thickness

    corners = (
        (start_x + normal_x, start_y + normal_y),
        (end_x + normal_x, end_y + normal_y),
        (end_x - normal_x, end_y - normal_y),
        (start_x - normal_x, start_y - normal_y),
    )

    base_z = request.base_elevation
    top_z = base_z + request.height

    if not isfinite(top_z):
        raise ValueError("Wall top elevation must be finite.")

    vertices = tuple(Point3D(x=x, y=y, z=z) for z in (base_z, top_z) for x, y in corners)

    faces = (
        (0, 1, 2),
        (0, 2, 3),
        (4, 6, 5),
        (4, 7, 6),
        (0, 5, 1),
        (0, 4, 5),
        (1, 6, 2),
        (1, 5, 6),
        (2, 7, 3),
        (2, 6, 7),
        (3, 4, 0),
        (3, 7, 4),
    )

    mesh = Mesh3D(
        vertices=vertices,
        faces=faces,
    )

    building_element = BuildingElement3D(
        source_element_id=element.element_id,
        element_type=element.element_type,
        name=element.name,
        level=element.level,
        material=element.material,
        mesh=mesh,
    )

    return WallBIMGenerationResult(
        building_element=building_element,
        source_element_id=element.element_id,
        unit=request.unit,
        source_page_number=element.page_number,
        source_geometry_index=element.geometry_index,
        model_units_per_drawing_unit=request.model_units_per_drawing_unit,
    )
