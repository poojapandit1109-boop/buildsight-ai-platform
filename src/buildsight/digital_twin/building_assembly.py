from pydantic import BaseModel, ConfigDict, Field, field_validator

from buildsight.geometry.model_3d import (
    MAX_BUILDING_ELEMENTS,
    BuildingElement3D,
    BuildingModel3D,
    Geometry3DUnit,
)


class BuildingAssemblyRequest(BaseModel):
    """Explicit inputs for assembling a building-level 3D model."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    name: str = Field(min_length=1, max_length=120)
    unit: Geometry3DUnit
    elements: tuple[BuildingElement3D, ...] = Field(
        min_length=1,
        max_length=MAX_BUILDING_ELEMENTS,
    )

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        normalized = value.strip()

        if not normalized:
            raise ValueError("Building name must not be blank.")

        return normalized

    @field_validator("elements", mode="before")
    @classmethod
    def require_building_element_instances(cls, value):
        if not isinstance(value, (list, tuple)):
            raise ValueError("Elements must be supplied as a list or tuple.")

        if not all(isinstance(element, BuildingElement3D) for element in value):
            raise ValueError("Every assembly element must be a BuildingElement3D instance.")

        return tuple(value)


def assemble_building_model(
    request: BuildingAssemblyRequest,
) -> BuildingModel3D:
    """Assemble existing BIM elements into a validated building model.

    The requested unit is an explicit caller declaration. Individual
    BuildingElement3D instances do not carry unit metadata, so this service
    cannot independently verify the units used by their vertex coordinates.

    Element order and element metadata are preserved. BuildingModel3D
    remains the authority for model identity, element-count limits,
    and duplicate element-ID validation.
    """

    if not isinstance(request, BuildingAssemblyRequest):
        raise TypeError("request must be a BuildingAssemblyRequest instance.")

    return BuildingModel3D(
        name=request.name,
        unit=request.unit,
        elements=request.elements,
    )
