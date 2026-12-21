"""Unified construction estimation workflow."""

from pydantic import BaseModel, ConfigDict, model_validator

from buildsight.estimation.cost_estimation import (
    CostEstimateReport,
    MaterialCostRule,
    ResourceCostRule,
    calculate_cost_estimate,
)
from buildsight.estimation.material_quantities import (
    MaterialQuantityReport,
    MaterialQuantityRule,
    calculate_material_quantities,
)
from buildsight.estimation.quantity_takeoff import (
    QuantityTakeoffReport,
    calculate_quantity_takeoff,
)
from buildsight.geometry import BuildingModel3D


class EstimationPipelineReport(BaseModel):
    """Immutable consolidated construction estimation report."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    quantity_report: QuantityTakeoffReport
    material_report: MaterialQuantityReport
    cost_report: CostEstimateReport

    @model_validator(mode="after")
    def validate_report_identity(self) -> "EstimationPipelineReport":
        quantity = self.quantity_report
        material = self.material_report
        cost = self.cost_report

        if not (quantity.model_id == material.model_id == cost.model_id):
            raise ValueError("Pipeline report model IDs must match.")

        if not (quantity.building_name == material.building_name == cost.building_name):
            raise ValueError("Pipeline report building names must match.")

        if quantity.unit != material.unit:
            raise ValueError("Pipeline report geometry units must match.")

        quantity_ids = {item.element_id for item in quantity.element_quantities}

        if len(quantity_ids) != len(quantity.element_quantities):
            raise ValueError("Quantity report element IDs must be unique.")

        if any(item.element_id not in quantity_ids for item in material.element_quantities):
            raise ValueError("Material report contains unknown element IDs.")

        return self


def run_estimation_pipeline(
    model: BuildingModel3D,
    material_quantity_rules: tuple[MaterialQuantityRule, ...],
    material_cost_rules: tuple[MaterialCostRule, ...],
    resource_cost_rules: tuple[ResourceCostRule, ...] = (),
) -> EstimationPipelineReport:
    """Calculate quantities, materials and costs from explicit rules."""

    quantity_report = calculate_quantity_takeoff(model)

    material_report = calculate_material_quantities(
        quantity_report,
        material_quantity_rules,
    )

    cost_report = calculate_cost_estimate(
        material_report,
        material_cost_rules,
        resource_cost_rules,
        quantity_report=quantity_report,
    )

    return EstimationPipelineReport(
        quantity_report=quantity_report,
        material_report=material_report,
        cost_report=cost_report,
    )
