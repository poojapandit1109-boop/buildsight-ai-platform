from __future__ import annotations

from enum import StrEnum
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from buildsight.geometry.construction_elements import ConstructionElementType

MAX_3D_COORDINATE = 1_000_000.0
MAX_MESH_VERTICES = 10_000
MAX_MESH_FACES = 20_000
MAX_BUILDING_ELEMENTS = 1_000


class Geometry3DUnit(StrEnum):
    """Explicit coordinate unit used throughout a building model."""

    MILLIMETRES = "mm"
    METRES = "m"


class Point3D(BaseModel):
    """Finite, bounded point in a three-dimensional coordinate space."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    x: float = Field(ge=-MAX_3D_COORDINATE, le=MAX_3D_COORDINATE, allow_inf_nan=False)
    y: float = Field(ge=-MAX_3D_COORDINATE, le=MAX_3D_COORDINATE, allow_inf_nan=False)
    z: float = Field(ge=-MAX_3D_COORDINATE, le=MAX_3D_COORDINATE, allow_inf_nan=False)

    @field_validator("x", "y", "z", mode="before")
    @classmethod
    def reject_boolean_coordinates(cls, value):
        if isinstance(value, bool):
            raise ValueError("Boolean values are not valid coordinates.")
        return value


class Mesh3D(BaseModel):
    """Bounded triangular mesh using zero-based vertex indices."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    vertices: tuple[Point3D, ...] = Field(
        min_length=3,
        max_length=MAX_MESH_VERTICES,
    )
    faces: tuple[tuple[int, int, int], ...] = Field(
        min_length=1,
        max_length=MAX_MESH_FACES,
    )

    @field_validator("faces", mode="before")
    @classmethod
    def validate_face_shape_and_integer_types(cls, value):
        if not isinstance(value, (list, tuple)):
            raise ValueError("Faces must be supplied as a sequence.")

        validated = []
        for face in value:
            if not isinstance(face, (list, tuple)) or len(face) != 3:
                raise ValueError("Every mesh face must contain exactly three indices.")

            if any(isinstance(index, bool) or not isinstance(index, int) for index in face):
                raise ValueError("Mesh face indices must be integers, not booleans.")

            validated.append(tuple(face))

        return tuple(validated)

    @model_validator(mode="after")
    def validate_mesh_integrity(self):
        vertex_count = len(self.vertices)

        for face_number, face in enumerate(self.faces):
            if len(set(face)) != 3:
                raise ValueError(f"Face {face_number} must reference three distinct vertices.")

            for index in face:
                if index < 0 or index >= vertex_count:
                    raise ValueError(f"Face {face_number} contains an out-of-range vertex index.")

            first, second, third = (self.vertices[index] for index in face)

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

            if cross == (0.0, 0.0, 0.0):
                raise ValueError(f"Face {face_number} is a degenerate triangle.")

        return self


class BuildingElement3D(BaseModel):
    """A 3D mesh associated with a construction element identity and metadata."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    element_id: UUID = Field(default_factory=uuid4)
    source_element_id: UUID | None = None
    element_type: ConstructionElementType
    name: str = Field(min_length=1, max_length=120)
    level: str | None = Field(default=None, min_length=1, max_length=80)
    material: str | None = Field(default=None, min_length=1, max_length=120)
    mesh: Mesh3D

    @field_validator("name", "level", "material")
    @classmethod
    def normalize_text_fields(cls, value):
        if value is None:
            return value

        normalized = value.strip()
        if not normalized:
            raise ValueError("Text fields must not be blank.")

        return normalized


class BuildingModel3D(BaseModel):
    """Initial building-level 3D model with one explicit coordinate unit."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    model_id: UUID = Field(default_factory=uuid4)
    name: str = Field(min_length=1, max_length=120)
    unit: Geometry3DUnit
    elements: tuple[BuildingElement3D, ...] = Field(
        min_length=1,
        max_length=MAX_BUILDING_ELEMENTS,
    )

    @field_validator("name")
    @classmethod
    def normalize_model_name(cls, value):
        normalized = value.strip()
        if not normalized:
            raise ValueError("Building model name must not be blank.")
        return normalized

    @model_validator(mode="after")
    def validate_element_identities(self):
        element_ids = [element.element_id for element in self.elements]

        if len(element_ids) != len(set(element_ids)):
            raise ValueError("Building element IDs must be unique within a model.")

        return self
