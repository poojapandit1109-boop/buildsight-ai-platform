from __future__ import annotations

from enum import StrEnum
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

MAX_GEOMETRY_INDEX = 4999
MAX_DRAWING_PAGE = 20
MAX_CONSTRUCTION_ELEMENTS = 1000
MAX_DIMENSION_MM = 1_000_000.0


class ConstructionElementType(StrEnum):
    WALL = "wall"
    FLOOR = "floor"
    SLAB = "slab"
    OPENING = "opening"


class ConstructionGeometryType(StrEnum):
    LINE = "line"
    RECTANGLE = "rectangle"


class ConstructionElementSource(StrEnum):
    MANUAL = "manual"
    VISION = "vision"
    IMPORTED = "imported"


class ConstructionElement(BaseModel):
    """Validated construction element linked to drawing geometry.

    Geometry coordinates remain in drawing space. Real-world dimensions
    must be calculated separately using an explicit drawing scale.
    """

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
    )

    element_id: UUID = Field(default_factory=uuid4)
    element_type: ConstructionElementType
    name: str = Field(min_length=1, max_length=120)

    page_number: int = Field(ge=1, le=MAX_DRAWING_PAGE)
    geometry_index: int = Field(ge=0, le=MAX_GEOMETRY_INDEX)
    geometry_type: ConstructionGeometryType

    source: ConstructionElementSource = ConstructionElementSource.MANUAL
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)

    level: str | None = Field(default=None, min_length=1, max_length=80)
    material: str | None = Field(default=None, min_length=1, max_length=120)

    width_mm: float | None = Field(
        default=None,
        gt=0,
        le=MAX_DIMENSION_MM,
    )
    height_mm: float | None = Field(
        default=None,
        gt=0,
        le=MAX_DIMENSION_MM,
    )
    thickness_mm: float | None = Field(
        default=None,
        gt=0,
        le=MAX_DIMENSION_MM,
    )

    @field_validator("page_number", "geometry_index", mode="before")
    @classmethod
    def reject_boolean_integer_values(cls, value):
        if isinstance(value, bool):
            raise ValueError("Boolean values are not valid integer identifiers.")

        return value

    @field_validator("name", "level", "material")
    @classmethod
    def normalize_text_fields(cls, value):
        if value is None:
            return value

        normalized = value.strip()
        if not normalized:
            raise ValueError("Text fields must not be blank.")

        return normalized

    @field_validator(
        "confidence",
        "width_mm",
        "height_mm",
        "thickness_mm",
        mode="before",
    )
    @classmethod
    def reject_boolean_numeric_values(cls, value):
        if isinstance(value, bool):
            raise ValueError("Boolean values are not valid numeric measurements.")

        return value

    @model_validator(mode="after")
    def validate_geometry_compatibility(self):
        """Ensure construction types reference compatible geometry."""

        if self.element_type == ConstructionElementType.WALL:
            if self.geometry_type not in (
                ConstructionGeometryType.LINE,
                ConstructionGeometryType.RECTANGLE,
            ):
                raise ValueError("Walls must reference line or rectangle geometry.")

        elif self.geometry_type != ConstructionGeometryType.RECTANGLE:
            raise ValueError(
                f"{self.element_type.value.capitalize()} elements "
                "must reference rectangle geometry."
            )

        if self.element_type == ConstructionElementType.OPENING:
            if self.width_mm is None or self.height_mm is None:
                raise ValueError("Openings require width_mm and height_mm.")

        if self.element_type == ConstructionElementType.WALL:
            if self.thickness_mm is not None and self.thickness_mm <= 0:
                raise ValueError("Wall thickness must be positive.")

        return self


class ConstructionElementCollection(BaseModel):
    """Bounded collection of construction elements for one drawing page."""

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
    )

    page_number: int = Field(ge=1, le=MAX_DRAWING_PAGE)
    elements: tuple[ConstructionElement, ...] = Field(
        min_length=1,
        max_length=MAX_CONSTRUCTION_ELEMENTS,
    )

    @field_validator("page_number", mode="before")
    @classmethod
    def reject_boolean_collection_page(cls, value):
        if isinstance(value, bool):
            raise ValueError("Boolean values are not valid page identifiers.")

        return value

    @model_validator(mode="after")
    def validate_collection(self):
        """Reject duplicate identities and cross-page references."""

        element_ids = [element.element_id for element in self.elements]

        if len(element_ids) != len(set(element_ids)):
            raise ValueError("Construction element IDs must be unique within a collection.")

        for element in self.elements:
            if element.page_number != self.page_number:
                raise ValueError("All construction elements must reference the collection page.")

        return self
