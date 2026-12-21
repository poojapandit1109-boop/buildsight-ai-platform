from uuid import uuid4

import pytest
from pydantic import ValidationError

from buildsight.estimation import (
    MaterialQuantityBasis,
    MaterialQuantityRule,
    calculate_material_quantities,
    calculate_quantity_takeoff,
)
from buildsight.geometry import (
    BuildingElement3D,
    BuildingModel3D,
    ConstructionElementType,
    Geometry3DUnit,
    Mesh3D,
    Point3D,
)

TETRAHEDRON_VERTICES = (
    Point3D(x=0, y=0, z=0),
    Point3D(x=1, y=0, z=0),
    Point3D(x=0, y=1, z=0),
    Point3D(x=0, y=0, z=1),
)

TETRAHEDRON_FACES = (
    (0, 2, 1),
    (0, 1, 3),
    (0, 3, 2),
    (1, 2, 3),
)


def make_mesh():
    return Mesh3D(vertices=TETRAHEDRON_VERTICES, faces=TETRAHEDRON_FACES)


def make_open_mesh():
    return Mesh3D(
        vertices=(
            Point3D(x=0, y=0, z=0),
            Point3D(x=1, y=0, z=0),
            Point3D(x=0, y=1, z=0),
        ),
        faces=((0, 1, 2),),
    )


def make_element(*, name="External wall", mesh=None):
    return BuildingElement3D(
        element_type=ConstructionElementType.WALL,
        name=name,
        level="Level 1",
        material="Concrete",
        mesh=mesh or make_mesh(),
    )


def make_model(*, elements=None, unit=Geometry3DUnit.MILLIMETRES):
    return BuildingModel3D(
        name="Test Building",
        unit=unit,
        elements=elements or (make_element(),),
    )


def make_area_rule(element_id, **overrides):
    values = {
        "material_name": "Wall coating",
        "target_element_ids": (element_id,),
        "basis": MaterialQuantityBasis.AREA,
        "consumption_rate": 2.5,
        "material_unit": "kg",
        "basis_unit": "mm²",
        "application_factor": 2.0,
    }
    values.update(overrides)
    return MaterialQuantityRule(**values)


def make_volume_rule(element_id, **overrides):
    values = {
        "material_name": "Concrete additive",
        "target_element_ids": (element_id,),
        "basis": MaterialQuantityBasis.VOLUME,
        "consumption_rate": 0.5,
        "material_unit": "kg",
        "basis_unit": "mm³",
        "application_factor": 1.0,
    }
    values.update(overrides)
    return MaterialQuantityRule(**values)


def make_takeoff_report(model=None):
    return calculate_quantity_takeoff(model or make_model())


def test_area_based_material_quantity_calculation():
    takeoff = make_takeoff_report()
    element_id = takeoff.element_quantities[0].element_id

    result = calculate_material_quantities(takeoff, (make_area_rule(element_id),))

    expected_area = (3 + 3**0.5) / 2
    expected_quantity = expected_area * 2.5 * 2.0

    assert result.calculation_count == 1
    assert result.rule_count == 1
    assert result.element_quantities[0].geometric_quantity == pytest.approx(expected_area)
    assert result.element_quantities[0].material_quantity == pytest.approx(expected_quantity)
    assert result.aggregates[0].total_quantity == pytest.approx(expected_quantity)


def test_aggregates_keep_different_material_units_separate():
    takeoff = make_takeoff_report()
    element_id = takeoff.element_quantities[0].element_id

    kilogram_rule = make_area_rule(element_id, material_unit="kg")
    litre_rule = make_area_rule(element_id, material_unit="L")

    result = calculate_material_quantities(
        takeoff,
        (kilogram_rule, litre_rule),
    )

    assert len(result.aggregates) == 2

    quantities_by_unit = {
        aggregate.material_unit: aggregate.total_quantity for aggregate in result.aggregates
    }

    expected_area = (3 + 3**0.5) / 2
    expected_quantity = expected_area * 2.5 * 2.0

    assert quantities_by_unit == {
        "kg": pytest.approx(expected_quantity),
        "L": pytest.approx(expected_quantity),
    }


def test_volume_based_material_quantity_calculation():
    takeoff = make_takeoff_report()
    element_id = takeoff.element_quantities[0].element_id

    result = calculate_material_quantities(takeoff, (make_volume_rule(element_id),))

    assert result.element_quantities[0].geometric_quantity == pytest.approx(1 / 6)
    assert result.element_quantities[0].material_quantity == pytest.approx(1 / 12)
    assert result.element_quantities[0].basis == MaterialQuantityBasis.VOLUME


def test_multiple_rules_can_target_the_same_element():
    takeoff = make_takeoff_report()
    element_id = takeoff.element_quantities[0].element_id

    first_rule = make_area_rule(element_id)
    second_rule = make_area_rule(
        element_id,
        material_name="Primer",
        consumption_rate=1.0,
        application_factor=1.0,
    )

    result = calculate_material_quantities(takeoff, (first_rule, second_rule))

    assert result.rule_count == 2
    assert result.calculation_count == 2
    assert len(result.element_quantities) == 2
    assert len(result.aggregates) == 2


def test_aggregate_counts_distinct_elements_for_repeated_applications():
    takeoff = make_takeoff_report()
    element_id = takeoff.element_quantities[0].element_id

    result = calculate_material_quantities(
        takeoff,
        (
            make_area_rule(element_id),
            make_area_rule(element_id, application_factor=1.0),
        ),
    )

    assert result.calculation_count == 2
    assert len(result.aggregates) == 1
    assert result.aggregates[0].element_count == 1

    expected_area = (3 + 3**0.5) / 2
    expected_total = expected_area * 2.5 * 3.0

    assert result.aggregates[0].total_quantity == pytest.approx(expected_total)


def test_multiple_elements_are_counted_once_in_aggregate():
    model = make_model(elements=(make_element(name="Wall A"), make_element(name="Wall B")))
    takeoff = make_takeoff_report(model)
    element_ids = tuple(item.element_id for item in takeoff.element_quantities)

    result = calculate_material_quantities(
        takeoff,
        (
            MaterialQuantityRule(
                material_name="Shared coating",
                target_element_ids=element_ids,
                basis=MaterialQuantityBasis.AREA,
                consumption_rate=1.0,
                material_unit="kg",
                basis_unit="mm²",
                application_factor=1.0,
            ),
        ),
    )

    assert result.calculation_count == 2
    assert result.aggregates[0].element_count == 2


def test_area_rule_rejects_incompatible_basis_unit():
    takeoff = make_takeoff_report()
    element_id = takeoff.element_quantities[0].element_id
    rule = make_area_rule(element_id, basis_unit="m²")

    with pytest.raises(ValueError, match="unit"):
        calculate_material_quantities(takeoff, (rule,))


def test_volume_rule_rejects_open_mesh():
    model = make_model(elements=(make_element(mesh=make_open_mesh()),))
    takeoff = make_takeoff_report(model)
    element_id = takeoff.element_quantities[0].element_id

    with pytest.raises(ValueError, match="open_mesh"):
        calculate_material_quantities(takeoff, (make_volume_rule(element_id),))


def test_unknown_target_element_is_rejected():
    takeoff = make_takeoff_report()
    rule = make_area_rule(uuid4())

    with pytest.raises(ValueError, match="element"):
        calculate_material_quantities(takeoff, (rule,))


def test_empty_rules_are_rejected():
    takeoff = make_takeoff_report()

    with pytest.raises(ValueError):
        calculate_material_quantities(takeoff, ())


def test_non_tuple_rules_are_rejected():
    takeoff = make_takeoff_report()
    element_id = takeoff.element_quantities[0].element_id
    rule = make_area_rule(element_id)

    with pytest.raises(TypeError, match="rules must be a tuple"):
        calculate_material_quantities(takeoff, [rule])


def test_duplicate_target_ids_are_rejected():
    element_id = uuid4()

    with pytest.raises(ValidationError):
        make_area_rule(element_id, target_element_ids=(element_id, element_id))


@pytest.mark.parametrize(
    "field,value",
    [
        ("consumption_rate", 0),
        ("consumption_rate", -1),
        ("consumption_rate", float("nan")),
        ("consumption_rate", float("inf")),
        ("consumption_rate", True),
        ("application_factor", 0),
        ("application_factor", -1),
        ("application_factor", float("nan")),
        ("application_factor", float("inf")),
        ("application_factor", True),
    ],
)
def test_rule_rejects_invalid_positive_numeric_values(field, value):
    with pytest.raises(ValidationError):
        make_area_rule(uuid4(), **{field: value})


def test_rule_rejects_blank_material_name():
    with pytest.raises(ValidationError):
        make_area_rule(uuid4(), material_name="   ")


def test_rule_rejects_blank_units():
    with pytest.raises(ValidationError):
        make_area_rule(uuid4(), material_unit="   ")


@pytest.mark.parametrize("field", ["consumption_rate", "application_factor"])
def test_element_material_quantity_rejects_zero_rule_values(field):
    takeoff = make_takeoff_report()
    element_id = takeoff.element_quantities[0].element_id
    result = calculate_material_quantities(
        takeoff,
        (make_area_rule(element_id),),
    )

    data = result.element_quantities[0].model_dump()
    data[field] = 0
    data["material_quantity"] = 0

    with pytest.raises(ValidationError):
        type(result.element_quantities[0]).model_validate(data)


def test_material_report_is_immutable():
    takeoff = make_takeoff_report()
    element_id = takeoff.element_quantities[0].element_id
    result = calculate_material_quantities(takeoff, (make_area_rule(element_id),))

    with pytest.raises(ValidationError):
        result.rule_count = 10


def test_source_takeoff_report_is_not_modified():
    takeoff = make_takeoff_report()
    original_dump = takeoff.model_dump()
    element_id = takeoff.element_quantities[0].element_id

    calculate_material_quantities(takeoff, (make_area_rule(element_id),))

    assert takeoff.model_dump() == original_dump


def test_material_report_json_round_trip():
    takeoff = make_takeoff_report()
    element_id = takeoff.element_quantities[0].element_id
    result = calculate_material_quantities(takeoff, (make_area_rule(element_id),))

    restored = type(result).model_validate_json(result.model_dump_json())

    assert restored == result


def test_material_report_rejects_incorrect_calculation_count():
    takeoff = make_takeoff_report()
    element_id = takeoff.element_quantities[0].element_id
    result = calculate_material_quantities(takeoff, (make_area_rule(element_id),))

    data = result.model_dump()
    data["calculation_count"] = 99

    with pytest.raises(ValidationError):
        type(result).model_validate(data)


def test_material_report_rejects_incorrect_aggregate_element_count():
    takeoff = make_takeoff_report()
    element_id = takeoff.element_quantities[0].element_id
    result = calculate_material_quantities(
        takeoff,
        (
            make_area_rule(element_id),
            make_area_rule(element_id, application_factor=1.0),
        ),
    )

    data = result.model_dump()
    data["aggregates"][0]["element_count"] = 2

    with pytest.raises(ValidationError):
        type(result).model_validate(data)
