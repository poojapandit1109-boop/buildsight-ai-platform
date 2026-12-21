from uuid import uuid4

import pytest
from pydantic import ValidationError

from buildsight.geometry.construction_elements import (
    ConstructionElement,
    ConstructionElementCollection,
    ConstructionElementSource,
    ConstructionElementType,
    ConstructionGeometryType,
)


def make_element(
    element_type=ConstructionElementType.WALL,
    geometry_type=ConstructionGeometryType.LINE,
    **overrides,
):
    values = {
        "element_type": element_type,
        "name": "Test construction element",
        "page_number": 1,
        "geometry_index": 0,
        "geometry_type": geometry_type,
    }
    values.update(overrides)
    return ConstructionElement(**values)


@pytest.mark.parametrize(
    ("element_type", "geometry_type"),
    [
        (ConstructionElementType.WALL, ConstructionGeometryType.LINE),
        (ConstructionElementType.WALL, ConstructionGeometryType.RECTANGLE),
        (ConstructionElementType.FLOOR, ConstructionGeometryType.RECTANGLE),
        (ConstructionElementType.SLAB, ConstructionGeometryType.RECTANGLE),
        (ConstructionElementType.OPENING, ConstructionGeometryType.RECTANGLE),
    ],
)
def test_accepts_supported_element_geometry_pairs(element_type, geometry_type):
    extra = (
        {"width_mm": 900, "height_mm": 2100}
        if element_type == ConstructionElementType.OPENING
        else {}
    )

    result = make_element(
        element_type=element_type,
        geometry_type=geometry_type,
        **extra,
    )

    assert result.element_type == element_type
    assert result.geometry_type == geometry_type


@pytest.mark.parametrize(
    "element_type",
    [
        ConstructionElementType.FLOOR,
        ConstructionElementType.SLAB,
        ConstructionElementType.OPENING,
    ],
)
def test_rejects_line_geometry_for_non_wall_elements(element_type):
    extra = (
        {"width_mm": 900, "height_mm": 2100}
        if element_type == ConstructionElementType.OPENING
        else {}
    )

    with pytest.raises(ValidationError, match="rectangle geometry"):
        make_element(
            element_type=element_type,
            geometry_type=ConstructionGeometryType.LINE,
            **extra,
        )


def test_opening_requires_width_and_height():
    with pytest.raises(ValidationError, match="require width_mm and height_mm"):
        make_element(
            element_type=ConstructionElementType.OPENING,
            geometry_type=ConstructionGeometryType.RECTANGLE,
        )


def test_opening_accepts_valid_dimensions():
    result = make_element(
        element_type=ConstructionElementType.OPENING,
        geometry_type=ConstructionGeometryType.RECTANGLE,
        width_mm=900,
        height_mm=2100,
    )

    assert result.width_mm == 900
    assert result.height_mm == 2100


@pytest.mark.parametrize(
    "field",
    ["width_mm", "height_mm", "thickness_mm"],
)
@pytest.mark.parametrize(
    "value",
    [0, -1, 1_000_001, float("inf"), float("nan")],
)
def test_rejects_invalid_optional_dimensions(field, value):
    with pytest.raises(ValidationError):
        make_element(**{field: value})


@pytest.mark.parametrize("confidence", [-0.1, 1.1, float("nan")])
def test_rejects_invalid_confidence(confidence):
    with pytest.raises(ValidationError):
        make_element(confidence=confidence)


def test_accepts_confidence_boundaries():
    assert make_element(confidence=0).confidence == 0
    assert make_element(confidence=1).confidence == 1


def test_rejects_invalid_geometry_index():
    with pytest.raises(ValidationError):
        make_element(geometry_index=5000)


def test_rejects_invalid_page_number():
    with pytest.raises(ValidationError):
        make_element(page_number=21)


def test_rejects_empty_name():
    with pytest.raises(ValidationError):
        make_element(name="")


def test_rejects_unknown_fields():
    with pytest.raises(ValidationError):
        make_element(unexpected_field="not allowed")


def test_supports_material_and_level_metadata():
    result = make_element(
        material="Reinforced concrete",
        level="Ground floor",
        thickness_mm=200,
    )

    assert result.material == "Reinforced concrete"
    assert result.level == "Ground floor"
    assert result.thickness_mm == 200


def test_default_identity_is_unique():
    first = make_element()
    second = make_element()

    assert first.element_id != second.element_id


def test_element_is_immutable():
    result = make_element()

    with pytest.raises(ValidationError):
        result.name = "Modified"


def test_collection_accepts_valid_elements():
    first = make_element()
    second = make_element(
        element_type=ConstructionElementType.FLOOR,
        geometry_type=ConstructionGeometryType.RECTANGLE,
        geometry_index=1,
    )

    collection = ConstructionElementCollection(
        page_number=1,
        elements=(first, second),
    )

    assert len(collection.elements) == 2


def test_collection_rejects_cross_page_element():
    element = make_element(page_number=2)

    with pytest.raises(ValidationError, match="collection page"):
        ConstructionElementCollection(
            page_number=1,
            elements=(element,),
        )


def test_collection_rejects_duplicate_element_ids():
    identity = uuid4()
    first = make_element(element_id=identity)
    second = make_element(element_id=identity, geometry_index=1)

    with pytest.raises(ValidationError, match="IDs must be unique"):
        ConstructionElementCollection(
            page_number=1,
            elements=(first, second),
        )


def test_collection_rejects_empty_elements():
    with pytest.raises(ValidationError):
        ConstructionElementCollection(
            page_number=1,
            elements=(),
        )


def test_collection_rejects_more_than_maximum_elements():
    elements = tuple(make_element(geometry_index=index % 5000) for index in range(1001))

    with pytest.raises(ValidationError):
        ConstructionElementCollection(
            page_number=1,
            elements=elements,
        )


def test_element_json_round_trip():
    original = make_element(
        element_type=ConstructionElementType.OPENING,
        geometry_type=ConstructionGeometryType.RECTANGLE,
        width_mm=900,
        height_mm=2100,
        source=ConstructionElementSource.VISION,
        confidence=0.95,
    )

    restored = ConstructionElement.model_validate_json(original.model_dump_json())

    assert restored == original


def test_collection_json_round_trip():
    original = ConstructionElementCollection(
        page_number=1,
        elements=(
            make_element(),
            make_element(
                element_type=ConstructionElementType.SLAB,
                geometry_type=ConstructionGeometryType.RECTANGLE,
                geometry_index=1,
                thickness_mm=180,
            ),
        ),
    )

    restored = ConstructionElementCollection.model_validate_json(original.model_dump_json())

    assert restored == original


def test_default_source_is_manual():
    result = make_element()

    assert result.source == ConstructionElementSource.MANUAL


@pytest.mark.parametrize("field", ["name", "level", "material"])
def test_rejects_whitespace_only_text(field):
    with pytest.raises(ValidationError, match="must not be blank"):
        make_element(**{field: "   "})


def test_normalizes_text_fields():
    result = make_element(
        name="  External wall  ",
        level="  First floor  ",
        material="  Concrete  ",
    )

    assert result.name == "External wall"
    assert result.level == "First floor"
    assert result.material == "Concrete"


@pytest.mark.parametrize(
    "field",
    ["confidence", "width_mm", "height_mm", "thickness_mm"],
)
@pytest.mark.parametrize("value", [True, False])
def test_rejects_boolean_numeric_values(field, value):
    with pytest.raises(ValidationError, match="Boolean values"):
        make_element(**{field: value})


@pytest.mark.parametrize("field", ["page_number", "geometry_index"])
@pytest.mark.parametrize("value", [True, False])
def test_rejects_boolean_integer_values(field, value):
    with pytest.raises(ValidationError, match="Boolean values"):
        make_element(**{field: value})


@pytest.mark.parametrize("value", [True, False])
def test_collection_rejects_boolean_page_number(value):
    with pytest.raises(ValidationError, match="Boolean values"):
        ConstructionElementCollection(
            page_number=value,
            elements=(make_element(),),
        )
