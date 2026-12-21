"""Tests for the unified construction estimation pipeline."""

from uuid import uuid4

import pytest
from pydantic import ValidationError

from buildsight.estimation import (
    CostCategory,
    EstimationPipelineReport,
    MaterialCostRule,
    MaterialQuantityRule,
    ResourceCostRule,
    run_estimation_pipeline,
)
from buildsight.geometry import (
    BuildingElement3D,
    BuildingModel3D,
    ConstructionElementType,
    Geometry3DUnit,
    Mesh3D,
    Point3D,
)


@pytest.fixture
def model():
    vertices = (
        Point3D(x=0, y=0, z=0),
        Point3D(x=1, y=0, z=0),
        Point3D(x=0, y=1, z=0),
        Point3D(x=0, y=0, z=1),
    )

    faces = (
        (0, 2, 1),
        (0, 1, 3),
        (0, 3, 2),
        (1, 2, 3),
    )

    element = BuildingElement3D(
        element_type=ConstructionElementType.WALL,
        name="External wall",
        level="Level 1",
        material="Concrete",
        mesh=Mesh3D(vertices=vertices, faces=faces),
    )

    return BuildingModel3D(
        name="Pipeline Test Building",
        unit=Geometry3DUnit.MILLIMETRES,
        elements=(element,),
    )


@pytest.fixture
def material_rules(model):
    return (
        MaterialQuantityRule(
            material_name="Wall coating",
            target_element_ids=(model.elements[0].element_id,),
            basis="area",
            consumption_rate=2.5,
            material_unit="kg",
            basis_unit="mm\u00b2",
            application_factor=2.0,
        ),
    )


@pytest.fixture
def price_rules():
    return (
        MaterialCostRule(
            material_name="Wall coating",
            material_unit="kg",
            unit_price=12.0,
            currency="INR",
        ),
    )


@pytest.fixture
def report(model, material_rules, price_rules):
    return run_estimation_pipeline(
        model,
        material_rules,
        price_rules,
    )


def test_pipeline_returns_consolidated_report(report):
    assert isinstance(report, EstimationPipelineReport)

    assert report.quantity_report.element_count == 1
    assert report.material_report.calculation_count == 1
    assert len(report.cost_report.line_items) == 1


def test_pipeline_preserves_model_identity(report, model):
    assert report.quantity_report.model_id == model.model_id
    assert report.material_report.model_id == model.model_id
    assert report.cost_report.model_id == model.model_id


def test_pipeline_preserves_building_name(report, model):
    assert report.quantity_report.building_name == model.name
    assert report.material_report.building_name == model.name
    assert report.cost_report.building_name == model.name


def test_pipeline_preserves_geometry_units(report, model):
    assert report.quantity_report.unit == model.unit
    assert report.material_report.unit == model.unit


def test_pipeline_material_cost_reconciles(report):
    quantity = report.material_report.aggregates[0].total_quantity
    line = report.cost_report.line_items[0]

    assert line.category == CostCategory.MATERIAL
    assert line.quantity == pytest.approx(quantity)
    assert line.total_cost == pytest.approx(quantity * 12.0)
    assert line.currency == "INR"


def test_pipeline_includes_resource_costs(
    model,
    material_rules,
    price_rules,
):
    resource = ResourceCostRule(
        category=CostCategory.LABOUR,
        resource_name="Masonry labour",
        target_element_ids=(model.elements[0].element_id,),
        quantity_per_element=2.0,
        quantity_unit="hour",
        unit_price=500.0,
        currency="INR",
    )

    result = run_estimation_pipeline(
        model,
        material_rules,
        price_rules,
        (resource,),
    )

    labour = [
        item for item in result.cost_report.line_items if item.category == CostCategory.LABOUR
    ]

    assert len(labour) == 1
    assert labour[0].total_cost == pytest.approx(1000.0)


def test_pipeline_rejects_mismatched_model_id(report):
    wrong_cost = report.cost_report.model_copy(update={"model_id": uuid4()})

    with pytest.raises(ValidationError, match="model IDs must match"):
        EstimationPipelineReport(
            quantity_report=report.quantity_report,
            material_report=report.material_report,
            cost_report=wrong_cost,
        )


def test_pipeline_rejects_mismatched_building_name(report):
    wrong_cost = report.cost_report.model_copy(update={"building_name": "Different building"})

    with pytest.raises(ValidationError, match="building names must match"):
        EstimationPipelineReport(
            quantity_report=report.quantity_report,
            material_report=report.material_report,
            cost_report=wrong_cost,
        )


def test_pipeline_rejects_mismatched_units(report):
    wrong_material = report.material_report.model_copy(update={"unit": Geometry3DUnit.METRES})

    with pytest.raises(ValidationError, match="geometry units must match"):
        EstimationPipelineReport(
            quantity_report=report.quantity_report,
            material_report=wrong_material,
            cost_report=report.cost_report,
        )


def test_pipeline_rejects_unknown_material_element(report):
    item = report.material_report.element_quantities[0]

    wrong_item = item.model_copy(update={"element_id": uuid4()})

    wrong_material = report.material_report.model_copy(update={"element_quantities": (wrong_item,)})

    with pytest.raises(ValidationError, match="unknown element IDs"):
        EstimationPipelineReport(
            quantity_report=report.quantity_report,
            material_report=wrong_material,
            cost_report=report.cost_report,
        )


def test_pipeline_rejects_missing_material_prices(
    model,
    material_rules,
):
    with pytest.raises(ValueError, match="missing prices"):
        run_estimation_pipeline(
            model,
            material_rules,
            (),
        )


def test_pipeline_report_is_immutable(report):
    with pytest.raises(ValidationError):
        report.cost_report = report.cost_report


def test_pipeline_rejects_extra_fields(report):
    with pytest.raises(ValidationError, match="Extra inputs"):
        EstimationPipelineReport(
            quantity_report=report.quantity_report,
            material_report=report.material_report,
            cost_report=report.cost_report,
            unexpected=True,
        )
