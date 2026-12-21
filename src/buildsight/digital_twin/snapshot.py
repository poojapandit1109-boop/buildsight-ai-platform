from __future__ import annotations

from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from buildsight.digital_twin.building_spatial_validation import (
    BuildingSpatialValidationReport,
)
from buildsight.estimation.pipeline import EstimationPipelineReport
from buildsight.geometry.model_3d import BuildingModel3D


class DigitalTwinSnapshot(BaseModel):
    """Immutable, versioned snapshot of a building model and its reports."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    snapshot_id: UUID = Field(default_factory=uuid4)
    version: int = Field(ge=1, le=1_000_000_000)
    building_model: BuildingModel3D
    spatial_validation_report: BuildingSpatialValidationReport
    estimation_report: EstimationPipelineReport | None = None

    @field_validator("version", mode="before")
    @classmethod
    def reject_boolean_versions(cls, value):
        if isinstance(value, bool):
            raise ValueError("Boolean values are not valid snapshot versions.")
        return value

    @model_validator(mode="after")
    def validate_snapshot_consistency(self):
        model = self.building_model
        spatial = self.spatial_validation_report

        if spatial.model_id != model.model_id:
            raise ValueError("Spatial validation report model_id must match the building model.")

        if spatial.unit != model.unit:
            raise ValueError("Spatial validation report unit must match the building model.")

        model_elements = {element.element_id: element for element in model.elements}

        spatial_elements = {extent.element_id: extent for extent in spatial.element_bounds}

        if set(spatial_elements) != set(model_elements):
            raise ValueError(
                "Spatial element bounds must contain exactly the building model elements."
            )

        for element_id, element in model_elements.items():
            extent = spatial_elements[element_id]

            if extent.element_name != element.name:
                raise ValueError("Spatial element names must match the building model elements.")

            for axis in ("x", "y", "z"):
                expected_minimum = min(getattr(vertex, axis) for vertex in element.mesh.vertices)
                expected_maximum = max(getattr(vertex, axis) for vertex in element.mesh.vertices)

                if (
                    getattr(extent.minimum, axis) != expected_minimum
                    or getattr(extent.maximum, axis) != expected_maximum
                ):
                    raise ValueError(
                        "Spatial element bounds must match the building model geometry."
                    )

        for finding in spatial.findings:
            if not set(finding.element_ids).issubset(model_elements):
                raise ValueError("Spatial findings must reference elements in the building model.")

        if self.estimation_report is not None:
            quantity_report = self.estimation_report.quantity_report

            if quantity_report.model_id != model.model_id:
                raise ValueError("Estimation report model_id must match the building model.")

            if quantity_report.building_name != model.name:
                raise ValueError("Estimation report building name must match the building model.")

            if quantity_report.unit != model.unit:
                raise ValueError("Estimation report unit must match the building model.")

            quantity_elements = {
                item.element_id: item for item in quantity_report.element_quantities
            }

            if set(quantity_elements) != set(model_elements):
                raise ValueError(
                    "Quantity report must contain exactly the building model elements."
                )

            for element_id, element in model_elements.items():
                quantity = quantity_elements[element_id]

                if quantity.element_name != element.name:
                    raise ValueError("Quantity element names must match the building model.")

                if quantity.source_element_id != element.source_element_id:
                    raise ValueError("Quantity source element IDs must match the building model.")

                if quantity.element_type != element.element_type:
                    raise ValueError("Quantity element types must match the building model.")

                if quantity.level != element.level:
                    raise ValueError("Quantity element levels must match the building model.")

                if quantity.material != element.material:
                    raise ValueError("Quantity element materials must match the building model.")

        return self


def create_digital_twin_snapshot(
    building_model: BuildingModel3D,
    spatial_validation_report: BuildingSpatialValidationReport,
    estimation_report: EstimationPipelineReport | None = None,
    *,
    version: int = 1,
) -> DigitalTwinSnapshot:
    """Create a validated snapshot without mutating its source models."""

    if not isinstance(building_model, BuildingModel3D):
        raise TypeError("building_model must be a BuildingModel3D instance.")

    if not isinstance(spatial_validation_report, BuildingSpatialValidationReport):
        raise TypeError(
            "spatial_validation_report must be a BuildingSpatialValidationReport instance."
        )

    if estimation_report is not None and not isinstance(
        estimation_report,
        EstimationPipelineReport,
    ):
        raise TypeError("estimation_report must be an EstimationPipelineReport instance or None.")

    return DigitalTwinSnapshot(
        version=version,
        building_model=building_model,
        spatial_validation_report=spatial_validation_report,
        estimation_report=estimation_report,
    )
