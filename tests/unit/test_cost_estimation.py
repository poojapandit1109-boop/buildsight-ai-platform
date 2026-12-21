from uuid import uuid4

import pytest
from pydantic import ValidationError

from buildsight.estimation.cost_estimation import (
    CostAggregate,
    CostCategory,
    CostEstimateReport,
    CostLineItem,
    MaterialCostRule,
    ResourceCostRule,
    calculate_cost_estimate,
)
from buildsight.estimation.material_quantities import (
    MaterialQuantityRule,
    calculate_material_quantities,
)
from buildsight.estimation.quantity_takeoff import calculate_quantity_takeoff
from buildsight.geometry import (
    BuildingElement3D,
    BuildingModel3D,
    ConstructionElementType,
    Geometry3DUnit,
    Mesh3D,
    Point3D,
)

VERTICES = (
    Point3D(x=0, y=0, z=0),
    Point3D(x=1, y=0, z=0),
    Point3D(x=0, y=1, z=0),
    Point3D(x=0, y=0, z=1),
)

FACES = (
    (0, 2, 1),
    (0, 1, 3),
    (0, 3, 2),
    (1, 2, 3),
)


def make_element(name="External wall"):
    return BuildingElement3D(
        element_type=ConstructionElementType.WALL,
        name=name,
        level="Level 1",
        material="Concrete",
        mesh=Mesh3D(vertices=VERTICES, faces=FACES),
    )


def make_model(elements=None):
    return BuildingModel3D(
        name="Cost Test Building",
        unit=Geometry3DUnit.MILLIMETRES,
        elements=elements if elements is not None else (make_element(),),
    )


def make_reports(*, elements=None, material_target_indices=None):
    model = make_model(elements)
    takeoff = calculate_quantity_takeoff(model)

    if material_target_indices is None:
        material_target_indices = (0,)

    target_ids = tuple(
        takeoff.element_quantities[index].element_id for index in material_target_indices
    )

    material_rule = MaterialQuantityRule(
        material_name="Wall coating",
        target_element_ids=target_ids,
        basis="area",
        consumption_rate=2.5,
        material_unit="kg",
        basis_unit="mm²",
        application_factor=2.0,
    )

    material_report = calculate_material_quantities(
        takeoff,
        (material_rule,),
    )

    return takeoff, material_report


def make_material_rule(**overrides):
    values = {
        "material_name": "Wall coating",
        "material_unit": "kg",
        "unit_price": 12.0,
        "currency": "INR",
    }
    values.update(overrides)
    return MaterialCostRule(**values)


def make_resource_rule(element_id, **overrides):
    values = {
        "category": CostCategory.LABOUR,
        "resource_name": "Masonry labour",
        "target_element_ids": (element_id,),
        "quantity_per_element": 2.0,
        "quantity_unit": "hour",
        "unit_price": 500.0,
        "currency": "INR",
    }
    values.update(overrides)
    return ResourceCostRule(**values)


def calculate_default_cost(material_report, **kwargs):
    return calculate_cost_estimate(
        material_report,
        (make_material_rule(),),
        **kwargs,
    )


def test_material_cost_is_calculated_from_explicit_unit_price():
    _, material_report = make_reports()

    result = calculate_default_cost(material_report)

    material = result.line_items[0]
    expected_quantity = material_report.aggregates[0].total_quantity

    assert material.category == CostCategory.MATERIAL
    assert material.item_name == "Wall coating"
    assert material.quantity == pytest.approx(expected_quantity)
    assert material.unit_price == pytest.approx(12.0)
    assert material.currency == "INR"
    assert material.total_cost == pytest.approx(expected_quantity * 12.0)


def test_material_pricing_matches_exact_name_and_unit():
    _, material_report = make_reports()

    with pytest.raises(ValueError, match="do not match"):
        calculate_cost_estimate(
            material_report,
            (make_material_rule(material_name="Different coating"),),
        )

    with pytest.raises(ValueError, match="do not match"):
        calculate_cost_estimate(
            material_report,
            (make_material_rule(material_unit="L"),),
        )


def test_missing_material_price_is_rejected():
    _, material_report = make_reports()

    with pytest.raises(ValueError, match="missing prices"):
        calculate_cost_estimate(material_report, ())


def test_unused_material_price_rule_is_rejected():
    _, material_report = make_reports()

    with pytest.raises(ValueError, match="unused pricing rules"):
        calculate_cost_estimate(
            material_report,
            (
                make_material_rule(),
                make_material_rule(
                    material_name="Unused material",
                    material_unit="L",
                ),
            ),
        )


def test_duplicate_material_price_rules_are_rejected():
    _, material_report = make_reports()

    with pytest.raises(ValueError, match="Duplicate material"):
        calculate_cost_estimate(
            material_report,
            (make_material_rule(), make_material_rule()),
        )


def test_labour_cost_uses_explicit_resource_quantity_and_rate():
    takeoff, material_report = make_reports()
    element_id = takeoff.element_quantities[0].element_id
    labour_rule = make_resource_rule(element_id)

    result = calculate_cost_estimate(
        material_report,
        (make_material_rule(),),
        resource_rules=(labour_rule,),
        quantity_report=takeoff,
    )

    labour = next(item for item in result.line_items if item.category == CostCategory.LABOUR)

    assert labour.element_id == element_id
    assert labour.quantity == pytest.approx(2.0)
    assert labour.quantity_unit == "hour"
    assert labour.unit_price == pytest.approx(500.0)
    assert labour.total_cost == pytest.approx(1000.0)


def test_equipment_cost_uses_explicit_resource_quantity_and_rate():
    takeoff, material_report = make_reports()
    element_id = takeoff.element_quantities[0].element_id

    equipment_rule = make_resource_rule(
        element_id,
        category=CostCategory.EQUIPMENT,
        resource_name="Concrete mixer",
        quantity_per_element=3.0,
        quantity_unit="hour",
        unit_price=250.0,
    )

    result = calculate_cost_estimate(
        material_report,
        (make_material_rule(),),
        resource_rules=(equipment_rule,),
        quantity_report=takeoff,
    )

    equipment = next(item for item in result.line_items if item.category == CostCategory.EQUIPMENT)

    assert equipment.element_id == element_id
    assert equipment.quantity == pytest.approx(3.0)
    assert equipment.total_cost == pytest.approx(750.0)


def test_resource_rules_require_original_quantity_report():
    _, material_report = make_reports()
    element_id = material_report.element_quantities[0].element_id

    with pytest.raises(ValueError, match="quantity_report is required"):
        calculate_cost_estimate(
            material_report,
            (make_material_rule(),),
            resource_rules=(make_resource_rule(element_id),),
        )


def test_resource_rules_can_target_elements_without_material_calculations():
    takeoff, material_report = make_reports(
        elements=(make_element("Wall A"), make_element("Wall B")),
        material_target_indices=(0,),
    )

    first_id = takeoff.element_quantities[0].element_id
    second_id = takeoff.element_quantities[1].element_id

    assert first_id != second_id
    assert len(material_report.element_quantities) == 1

    result = calculate_cost_estimate(
        material_report,
        (make_material_rule(),),
        resource_rules=(make_resource_rule(second_id),),
        quantity_report=takeoff,
    )

    labour = next(item for item in result.line_items if item.category == CostCategory.LABOUR)

    assert labour.element_id == second_id


def test_resource_rule_rejects_element_outside_quantity_report():
    takeoff, material_report = make_reports()
    unknown_id = uuid4()

    with pytest.raises(ValueError, match="not in the material report"):
        calculate_cost_estimate(
            material_report,
            (make_material_rule(),),
            resource_rules=(make_resource_rule(unknown_id),),
            quantity_report=takeoff,
        )


def test_quantity_report_must_match_material_report_identity():
    _, material_report = make_reports()
    different_takeoff, _ = make_reports()

    with pytest.raises(ValueError, match="same building model"):
        calculate_cost_estimate(
            material_report,
            (make_material_rule(),),
            quantity_report=different_takeoff,
        )


def test_costs_are_aggregated_by_category_and_currency():
    takeoff, material_report = make_reports()
    element_id = takeoff.element_quantities[0].element_id

    rules = (
        make_resource_rule(
            element_id,
            category=CostCategory.LABOUR,
            resource_name="Local labour",
            currency="INR",
        ),
        make_resource_rule(
            element_id,
            category=CostCategory.EQUIPMENT,
            resource_name="Imported equipment",
            currency="USD",
            unit_price=10.0,
        ),
    )

    result = calculate_cost_estimate(
        material_report,
        (make_material_rule(),),
        resource_rules=rules,
        quantity_report=takeoff,
    )

    groups = {(item.category, item.currency): item.total_cost for item in result.aggregates}

    assert (CostCategory.MATERIAL, "INR") in groups
    assert (CostCategory.LABOUR, "INR") in groups
    assert (CostCategory.EQUIPMENT, "USD") in groups
    assert len(groups) == 3


def test_same_currency_categories_remain_separate():
    takeoff, material_report = make_reports()
    element_id = takeoff.element_quantities[0].element_id

    result = calculate_cost_estimate(
        material_report,
        (make_material_rule(),),
        resource_rules=(
            make_resource_rule(element_id, category=CostCategory.LABOUR),
            make_resource_rule(
                element_id,
                category=CostCategory.EQUIPMENT,
                resource_name="Mixer",
            ),
        ),
        quantity_report=takeoff,
    )

    categories = {item.category for item in result.aggregates if item.currency == "INR"}

    assert categories == {
        CostCategory.MATERIAL,
        CostCategory.LABOUR,
        CostCategory.EQUIPMENT,
    }


def test_resource_rule_rejects_material_category():
    element_id = uuid4()

    with pytest.raises(ValidationError):
        make_resource_rule(element_id, category=CostCategory.MATERIAL)


def test_resource_rule_rejects_duplicate_target_ids():
    element_id = uuid4()

    with pytest.raises(ValidationError, match="must be unique"):
        make_resource_rule(
            element_id,
            target_element_ids=(element_id, element_id),
        )


@pytest.mark.parametrize(
    "value",
    [
        True,
        float("nan"),
        float("inf"),
        -1,
        1e31,
    ],
)
def test_material_price_rejects_invalid_numeric_values(value):
    with pytest.raises(ValidationError):
        make_material_rule(unit_price=value)


@pytest.mark.parametrize(
    "currency",
    [
        "inr",
        "IN",
        "INRR",
        "",
        "123",
    ],
)
def test_material_price_rejects_invalid_currency_codes(currency):
    with pytest.raises(ValidationError):
        make_material_rule(currency=currency)


def test_resource_rule_rejects_invalid_numeric_values():
    element_id = uuid4()

    with pytest.raises(ValidationError):
        make_resource_rule(element_id, quantity_per_element=0)

    with pytest.raises(ValidationError):
        make_resource_rule(element_id, unit_price=float("nan"))


def test_cost_line_item_reconciles_total_cost():
    with pytest.raises(ValidationError, match="does not match"):
        CostLineItem(
            category=CostCategory.MATERIAL,
            item_name="Concrete",
            element_count=1,
            quantity=10.0,
            quantity_unit="kg",
            unit_price=5.0,
            currency="INR",
            total_cost=49.0,
        )


def test_material_line_item_cannot_have_element_id():
    with pytest.raises(ValidationError, match="must not have an element ID"):
        CostLineItem(
            category=CostCategory.MATERIAL,
            item_name="Concrete",
            element_id=uuid4(),
            element_count=1,
            quantity=10.0,
            quantity_unit="kg",
            unit_price=5.0,
            currency="INR",
            total_cost=50.0,
        )


def test_resource_line_item_requires_element_id():
    with pytest.raises(ValidationError, match="require an element ID"):
        CostLineItem(
            category=CostCategory.LABOUR,
            item_name="Labour",
            element_count=1,
            quantity=2.0,
            quantity_unit="hour",
            unit_price=500.0,
            currency="INR",
            total_cost=1000.0,
        )


def test_cost_aggregate_rejects_invalid_currency():
    with pytest.raises(ValidationError):
        CostAggregate(
            category=CostCategory.MATERIAL,
            currency="inr",
            line_item_count=1,
            total_cost=100.0,
        )


def test_report_rejects_incorrect_aggregate_total():
    _, material_report = make_reports()
    result = calculate_default_cost(material_report)

    data = result.model_dump()
    data["aggregates"][0]["total_cost"] += 1.0

    with pytest.raises(ValidationError, match="does not reconcile"):
        CostEstimateReport.model_validate(data)


def test_report_rejects_duplicate_aggregate_groups():
    _, material_report = make_reports()
    result = calculate_default_cost(material_report)

    data = result.model_dump()
    data["aggregates"] = list(data["aggregates"])
    data["aggregates"].append(data["aggregates"][0])

    with pytest.raises(ValidationError, match="unique"):
        CostEstimateReport.model_validate(data)


def test_cost_report_is_immutable():
    _, material_report = make_reports()
    result = calculate_default_cost(material_report)

    with pytest.raises(ValidationError):
        result.building_name = "Changed building"


def test_cost_report_json_round_trip():
    _, material_report = make_reports()
    result = calculate_default_cost(material_report)

    restored = CostEstimateReport.model_validate_json(result.model_dump_json())

    assert restored == result


def test_calculator_rejects_non_tuple_rules():
    _, material_report = make_reports()

    with pytest.raises(TypeError, match="must be a tuple"):
        calculate_cost_estimate(
            material_report,
            [make_material_rule()],
        )


def test_calculator_rejects_wrong_material_report_type():
    with pytest.raises(TypeError, match="MaterialQuantityReport"):
        calculate_cost_estimate(
            object(),
            (make_material_rule(),),
        )


def test_calculator_rejects_wrong_resource_rule_type():
    _, material_report = make_reports()

    with pytest.raises(TypeError, match="ResourceCostRule"):
        calculate_cost_estimate(
            material_report,
            (make_material_rule(),),
            resource_rules=(object(),),
        )
