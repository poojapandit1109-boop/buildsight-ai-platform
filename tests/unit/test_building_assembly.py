from uuid import uuid4

import pytest
from pydantic import ValidationError

from buildsight.digital_twin import (
    BuildingAssemblyRequest,
    assemble_building_model,
)
from buildsight.geometry import (
    BuildingElement3D,
    BuildingModel3D,
    ConstructionElementType,
    Geometry3DUnit,
    Mesh3D,
    Point3D,
)


def make_element(
    *,
    name: str = "External wall",
    element_type: ConstructionElementType = ConstructionElementType.WALL,
    source_element_id=None,
) -> BuildingElement3D:
    return BuildingElement3D(
        source_element_id=source_element_id or uuid4(),
        element_type=element_type,
        name=name,
        level="Level 1",
        material="Concrete",
        mesh=Mesh3D(
            vertices=(
                Point3D(x=0, y=0, z=0),
                Point3D(x=100, y=0, z=0),
                Point3D(x=0, y=100, z=0),
            ),
            faces=((0, 1, 2),),
        ),
    )


def make_request(**overrides) -> BuildingAssemblyRequest:
    values = {
        "name": "Office Building",
        "unit": Geometry3DUnit.MILLIMETRES,
        "elements": (make_element(),),
    }
    values.update(overrides)
    return BuildingAssemblyRequest(**values)


def test_assembles_single_building_element():
    element = make_element()

    model = assemble_building_model(make_request(elements=(element,)))

    assert isinstance(model, BuildingModel3D)
    assert model.name == "Office Building"
    assert model.unit == Geometry3DUnit.MILLIMETRES
    assert model.elements == (element,)


def test_assembles_multiple_elements():
    elements = (
        make_element(name="External wall"),
        make_element(name="Internal wall"),
        make_element(
            name="Floor slab",
            element_type=ConstructionElementType.FLOOR,
        ),
    )

    model = assemble_building_model(make_request(elements=elements))

    assert len(model.elements) == 3
    assert model.elements == elements


def test_preserves_element_order():
    elements = tuple(make_element(name=f"Element {index}") for index in range(5))

    model = assemble_building_model(make_request(elements=elements))

    assert [element.name for element in model.elements] == [
        "Element 0",
        "Element 1",
        "Element 2",
        "Element 3",
        "Element 4",
    ]


def test_preserves_element_ids_and_source_ids():
    elements = (make_element(), make_element())

    model = assemble_building_model(make_request(elements=elements))

    assert [item.element_id for item in model.elements] == [item.element_id for item in elements]
    assert [item.source_element_id for item in model.elements] == [
        item.source_element_id for item in elements
    ]


def test_preserves_element_metadata_and_meshes():
    elements = (
        make_element(name="External wall"),
        make_element(
            name="Concrete floor",
            element_type=ConstructionElementType.FLOOR,
        ),
    )

    model = assemble_building_model(make_request(elements=elements))

    for actual, expected in zip(model.elements, elements, strict=True):
        assert actual.element_type == expected.element_type
        assert actual.name == expected.name
        assert actual.level == expected.level
        assert actual.material == expected.material
        assert actual.mesh == expected.mesh


def test_normalizes_building_name():
    model = assemble_building_model(make_request(name="  Commercial Building  "))

    assert model.name == "Commercial Building"


@pytest.mark.parametrize(
    "unit",
    [
        Geometry3DUnit.MILLIMETRES,
        Geometry3DUnit.METRES,
    ],
)
def test_preserves_declared_model_unit(unit):
    model = assemble_building_model(make_request(unit=unit))

    assert model.unit == unit


def test_accepts_unit_string_supported_by_geometry_model():
    model = assemble_building_model(make_request(unit="mm"))

    assert model.unit == Geometry3DUnit.MILLIMETRES


def test_building_model_receives_a_generated_model_id():
    model = assemble_building_model(make_request())

    assert model.model_id is not None


def test_assembly_does_not_mutate_source_elements():
    elements = (make_element(), make_element())
    original = tuple(element.model_dump() for element in elements)

    assemble_building_model(make_request(elements=elements))

    assert tuple(element.model_dump() for element in elements) == original


def test_assembly_preserves_element_object_values():
    elements = (make_element(), make_element())

    model = assemble_building_model(make_request(elements=elements))

    assert model.elements == elements


def test_rejects_empty_element_collection():
    with pytest.raises(ValidationError):
        make_request(elements=())


def test_rejects_non_collection_elements():
    with pytest.raises(ValidationError, match="list or tuple"):
        make_request(elements=make_element())


@pytest.mark.parametrize(
    "value",
    [
        "not-an-element",
        123,
        None,
        {},
    ],
)
def test_rejects_non_building_element_items(value):
    with pytest.raises(ValidationError, match="BuildingElement3D"):
        make_request(elements=(value,))


def test_rejects_dictionary_element_instead_of_model_instance():
    element_data = make_element().model_dump()

    with pytest.raises(ValidationError, match="BuildingElement3D"):
        make_request(elements=(element_data,))


@pytest.mark.parametrize("name", ["", " ", "   "])
def test_rejects_blank_building_name(name):
    with pytest.raises(ValidationError):
        make_request(name=name)


def test_rejects_building_name_longer_than_supported_limit():
    with pytest.raises(ValidationError):
        make_request(name="B" * 121)


def test_rejects_unsupported_unit():
    with pytest.raises(ValidationError):
        make_request(unit="feet")


def test_rejects_unknown_request_fields():
    with pytest.raises(ValidationError):
        BuildingAssemblyRequest(
            name="Building",
            unit=Geometry3DUnit.MILLIMETRES,
            elements=(make_element(),),
            unexpected=True,
        )


def test_request_is_immutable():
    request = make_request()

    with pytest.raises(ValidationError):
        request.name = "Changed"


def test_rejects_duplicate_element_ids_during_assembly():
    element = make_element()
    duplicate = element.model_copy(deep=True)

    request = make_request(elements=(element, duplicate))

    with pytest.raises(ValidationError, match="unique"):
        assemble_building_model(request)


def test_accepts_elements_at_building_model_limit():
    elements = tuple(make_element(name=f"Element {index}") for index in range(1000))

    model = assemble_building_model(make_request(elements=elements))

    assert len(model.elements) == 1000


def test_rejects_more_than_building_model_limit():
    elements = tuple(make_element(name=f"Element {index}") for index in range(1001))

    with pytest.raises(ValidationError):
        make_request(elements=elements)


def test_assembled_model_supports_json_round_trip():
    elements = (make_element(), make_element())

    model = assemble_building_model(make_request(elements=elements))

    restored = BuildingModel3D.model_validate_json(model.model_dump_json())

    assert restored == model


def test_rejects_wrong_assembly_request_type():
    with pytest.raises(TypeError, match="BuildingAssemblyRequest"):
        assemble_building_model({})
