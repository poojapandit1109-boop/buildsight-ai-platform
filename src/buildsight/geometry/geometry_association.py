from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from buildsight.geometry.construction_elements import (
    ConstructionElementCollection,
    ConstructionGeometryType,
)
from buildsight.ingestion.schemas import DrawingGeometryExtractionResponse

MAX_GEOMETRY_ASSOCIATIONS = 1000


class GeometryAssociationError(ValueError):
    """Raised when construction elements cannot be associated with drawing geometry."""


class GeometryAssociation(BaseModel):
    """Validated reference from a construction element to drawing geometry."""

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
    )

    element_id: UUID
    page_number: int = Field(ge=1, le=20)
    geometry_index: int = Field(ge=0, le=4999)
    geometry_type: ConstructionGeometryType


class GeometryAssociationResult(BaseModel):
    """Validated geometry associations for one drawing page."""

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
    )

    page_number: int = Field(ge=1, le=20)
    geometry_count: int = Field(ge=0, le=5000)
    associations: tuple[GeometryAssociation, ...] = Field(
        min_length=1,
        max_length=MAX_GEOMETRY_ASSOCIATIONS,
    )


def associate_construction_elements(
    collection: ConstructionElementCollection,
    extraction: DrawingGeometryExtractionResponse,
) -> GeometryAssociationResult:
    """Validate construction element references against extracted page geometry.

    Geometry indices are zero-based positions in the extraction response.
    Drawing coordinates remain in drawing space and are not converted to
    real-world dimensions by this function.
    """

    if not isinstance(collection, ConstructionElementCollection):
        raise GeometryAssociationError("collection must be a ConstructionElementCollection.")

    if not isinstance(extraction, DrawingGeometryExtractionResponse):
        raise GeometryAssociationError("extraction must be a DrawingGeometryExtractionResponse.")

    if collection.page_number != extraction.page_number:
        raise GeometryAssociationError(
            "Construction collection and geometry extraction must reference the same drawing page."
        )

    if extraction.geometry_count != len(extraction.geometries):
        raise GeometryAssociationError(
            "Extraction geometry_count must match the number of geometry primitives."
        )

    associations = []

    for element in collection.elements:
        index = element.geometry_index

        if index >= len(extraction.geometries):
            raise GeometryAssociationError(
                f"Geometry index {index} for element {element.element_id} "
                f"does not exist on page {collection.page_number}."
            )

        primitive = extraction.geometries[index]

        if primitive.geometry_type != element.geometry_type.value:
            raise GeometryAssociationError(
                f"Geometry type mismatch for element {element.element_id} "
                f"at index {index}: expected {element.geometry_type.value}, "
                f"found {primitive.geometry_type}."
            )

        associations.append(
            GeometryAssociation(
                element_id=element.element_id,
                page_number=collection.page_number,
                geometry_index=index,
                geometry_type=element.geometry_type,
            )
        )

    return GeometryAssociationResult(
        page_number=collection.page_number,
        geometry_count=len(extraction.geometries),
        associations=tuple(associations),
    )
