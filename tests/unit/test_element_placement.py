from uuid import uuid4

import pytest
from pydantic import ValidationError

from buildsight.digital_twin import (
    BuildingElementPlacement,
    place_building_element,
)
from buildsight.geometry import (
    BuildingElement3D,
    ConstructionElementType,
    Mesh3D,
    Point3D,
)


def make_element():
    return BuildingElement3D(
        element_id=uuid4(),
        source_element_id=uuid4(),
        element_type=ConstructionElementType.WALL,
        name="External wall",
        level="Level 1",
        material="Concrete",
        mesh=Mesh3D(
            vertices=(
                Point3D(x=1, y=0, z=0),
                Point3D(x=2, y=0, z=0),
                Point3D(x=1, y=1, z=0),
            ),
            faces=((0, 1, 2),),
        ),
    )


def test_default_placement_is_identity():
    element = make_element()

    result = place_building_element(
        element,
        BuildingElementPlacement(),
    )

    assert result == element
    assert result is not element
    assert result.mesh is not element.mesh


def test_translation_moves_all_coordinates():
    element = make_element()

    result = place_building_element(
        element,
        BuildingElementPlacement(
            translation_x=10,
            translation_y=-5,
            translation_z=3,
        ),
    )

    assert result.mesh.vertices == (
        Point3D(x=11, y=-5, z=3),
        Point3D(x=12, y=-5, z=3),
        Point3D(x=11, y=-4, z=3),
    )


@pytest.mark.parametrize(
    ("angle", "expected"),
    [
        (0, (1, 0)),
        (90, (0, 1)),
        (180, (-1, 0)),
        (270, (0, -1)),
        (-90, (0, -1)),
    ],
)
def test_rotation_around_z_axis(angle, expected):
    element = make_element()

    result = place_building_element(
        element,
        BuildingElementPlacement(rotation_z_degrees=angle),
    )

    assert result.mesh.vertices[0].x == pytest.approx(expected[0])
    assert result.mesh.vertices[0].y == pytest.approx(expected[1])
    assert result.mesh.vertices[0].z == 0


def test_arbitrary_rotation_uses_degrees():
    element = make_element()

    result = place_building_element(
        element,
        BuildingElementPlacement(rotation_z_degrees=30),
    )

    assert result.mesh.vertices[0].x == pytest.approx(math_cos_30())
    assert result.mesh.vertices[0].y == pytest.approx(0.5)


def math_cos_30():
    return 3**0.5 / 2


def test_combined_rotation_and_translation():
    element = make_element()

    result = place_building_element(
        element,
        BuildingElementPlacement(
            translation_x=10,
            translation_y=20,
            translation_z=5,
            rotation_z_degrees=90,
        ),
    )

    first = result.mesh.vertices[0]

    assert first.x == pytest.approx(10)
    assert first.y == pytest.approx(21)
    assert first.z == 5


def test_rotation_does_not_change_vertical_coordinates():
    element = make_element()

    result = place_building_element(
        element,
        BuildingElementPlacement(
            translation_z=7,
            rotation_z_degrees=45,
        ),
    )

    assert [point.z for point in result.mesh.vertices] == [7, 7, 7]


def test_placement_preserves_element_identity_and_metadata():
    element = make_element()

    result = place_building_element(
        element,
        BuildingElementPlacement(translation_x=10),
    )

    assert result.element_id == element.element_id
    assert result.source_element_id == element.source_element_id
    assert result.element_type == element.element_type
    assert result.name == element.name
    assert result.level == element.level
    assert result.material == element.material


def test_placement_preserves_mesh_topology():
    element = make_element()

    result = place_building_element(
        element,
        BuildingElementPlacement(rotation_z_degrees=45),
    )

    assert len(result.mesh.vertices) == len(element.mesh.vertices)
    assert result.mesh.faces == element.mesh.faces


def test_placement_does_not_mutate_source_element():
    element = make_element()
    original_vertices = element.mesh.vertices
    original_faces = element.mesh.faces

    place_building_element(
        element,
        BuildingElementPlacement(
            translation_x=100,
            translation_y=200,
            rotation_z_degrees=90,
        ),
    )

    assert element.mesh.vertices == original_vertices
    assert element.mesh.faces == original_faces


@pytest.mark.parametrize(
    "field",
    [
        "translation_x",
        "translation_y",
        "translation_z",
        "rotation_z_degrees",
    ],
)
@pytest.mark.parametrize("value", [True, False])
def test_placement_rejects_boolean_values(field, value):
    with pytest.raises(ValidationError):
        BuildingElementPlacement(**{field: value})


@pytest.mark.parametrize(
    "value",
    [float("nan"), float("inf"), float("-inf")],
)
@pytest.mark.parametrize(
    "field",
    [
        "translation_x",
        "translation_y",
        "translation_z",
        "rotation_z_degrees",
    ],
)
def test_placement_rejects_non_finite_values(field, value):
    with pytest.raises(ValidationError):
        BuildingElementPlacement(**{field: value})


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("translation_x", 1_000_001),
        ("translation_x", -1_000_001),
        ("translation_y", 1_000_001),
        ("translation_y", -1_000_001),
        ("translation_z", 1_000_001),
        ("translation_z", -1_000_001),
        ("rotation_z_degrees", 360_001),
        ("rotation_z_degrees", -360_001),
    ],
)
def test_placement_rejects_out_of_range_values(field, value):
    with pytest.raises(ValidationError):
        BuildingElementPlacement(**{field: value})


def test_placement_rejects_unknown_fields():
    with pytest.raises(ValidationError):
        BuildingElementPlacement(unexpected=True)


def test_placement_is_immutable():
    placement = BuildingElementPlacement(translation_x=5)

    with pytest.raises(ValidationError):
        placement.translation_x = 10


def test_transformed_coordinates_must_remain_within_point_bounds():
    element = make_element()

    with pytest.raises(ValidationError):
        place_building_element(
            element,
            BuildingElementPlacement(translation_x=1_000_000),
        )


def test_place_building_element_rejects_wrong_element_type():
    with pytest.raises(TypeError, match="BuildingElement3D"):
        place_building_element(object(), BuildingElementPlacement())


def test_place_building_element_rejects_wrong_placement_type():
    with pytest.raises(TypeError, match="BuildingElementPlacement"):
        place_building_element(make_element(), object())


def test_placement_json_round_trip():
    placement = BuildingElementPlacement(
        translation_x=10,
        translation_y=-20,
        translation_z=5,
        rotation_z_degrees=90,
    )

    restored = BuildingElementPlacement.model_validate_json(placement.model_dump_json())

    assert restored == placement
