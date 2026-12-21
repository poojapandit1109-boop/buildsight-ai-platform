import math

from pydantic import BaseModel, ConfigDict, Field, field_validator

from buildsight.geometry.model_3d import (
    BuildingElement3D,
    Mesh3D,
    Point3D,
)


class BuildingElementPlacement(BaseModel):
    """Explicit translation and vertical-axis rotation for a 3D element."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    translation_x: float = Field(default=0.0, ge=-1_000_000, le=1_000_000)
    translation_y: float = Field(default=0.0, ge=-1_000_000, le=1_000_000)
    translation_z: float = Field(default=0.0, ge=-1_000_000, le=1_000_000)
    rotation_z_degrees: float = Field(default=0.0, ge=-360_000, le=360_000)

    @field_validator(
        "translation_x",
        "translation_y",
        "translation_z",
        "rotation_z_degrees",
        mode="before",
    )
    @classmethod
    def reject_boolean_values(cls, value):
        if isinstance(value, bool):
            raise ValueError("Boolean values are not valid placement values.")
        return value


def place_building_element(
    element: BuildingElement3D,
    placement: BuildingElementPlacement,
) -> BuildingElement3D:
    """Return a transformed copy of a building element.

    Rotation is counter-clockwise around the global Z axis through the
    global origin (0, 0, 0), and is applied before translation. This is
    not a rotation around the element centroid or a local pivot.
    Coordinates and translations must use the same model unit.
    """

    if not isinstance(element, BuildingElement3D):
        raise TypeError("element must be a BuildingElement3D instance.")

    if not isinstance(placement, BuildingElementPlacement):
        raise TypeError("placement must be a BuildingElementPlacement instance.")

    angle = math.radians(placement.rotation_z_degrees)
    cosine = math.cos(angle)
    sine = math.sin(angle)

    transformed_vertices = []

    for vertex in element.mesh.vertices:
        x = vertex.x * cosine - vertex.y * sine
        y = vertex.x * sine + vertex.y * cosine

        transformed_vertices.append(
            Point3D(
                x=x + placement.translation_x,
                y=y + placement.translation_y,
                z=vertex.z + placement.translation_z,
            )
        )

    transformed_mesh = Mesh3D(
        vertices=tuple(transformed_vertices),
        faces=element.mesh.faces,
    )

    return BuildingElement3D(
        element_id=element.element_id,
        source_element_id=element.source_element_id,
        element_type=element.element_type,
        name=element.name,
        level=element.level,
        material=element.material,
        mesh=transformed_mesh,
    )
