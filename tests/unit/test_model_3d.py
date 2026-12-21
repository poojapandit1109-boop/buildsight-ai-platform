from uuid import uuid4

import pytest
from pydantic import ValidationError

from buildsight.geometry import (
    BuildingElement3D,
    BuildingModel3D,
    ConstructionElementType,
    Geometry3DUnit,
    Mesh3D,
    Point3D,
)

VALID_VERTICES = (
    {"x": 0, "y": 0, "z": 0},
    {"x": 1, "y": 0, "z": 0},
    {"x": 0, "y": 1, "z": 0},
)

VALID_FACES = ((0, 1, 2),)


def make_mesh(**overrides):
    values = {
        "vertices": VALID_VERTICES,
        "faces": VALID_FACES,
    }
    values.update(overrides)
    return Mesh3D(**values)


def make_element(**overrides):
    values = {
        "element_type": ConstructionElementType.WALL,
        "name": "External wall",
        "mesh": make_mesh(),
    }
    values.update(overrides)
    return BuildingElement3D(**values)


def make_model(**overrides):
    values = {
        "name": "Building A",
        "unit": Geometry3DUnit.MILLIMETRES,
        "elements": (make_element(),),
    }
    values.update(overrides)
    return BuildingModel3D(**values)


def test_point_3d_accepts_valid_coordinates():
    point = Point3D(x=1.5, y=-2, z=3)

    assert point.x == 1.5
    assert point.y == -2
    assert point.z == 3


@pytest.mark.parametrize("coordinate", [True, False])
@pytest.mark.parametrize("axis", ["x", "y", "z"])
def test_point_3d_rejects_boolean_coordinates(axis, coordinate):
    values = {"x": 0, "y": 0, "z": 0}
    values[axis] = coordinate

    with pytest.raises(ValidationError):
        Point3D(**values)


@pytest.mark.parametrize("coordinate", [float("nan"), float("inf"), float("-inf")])
@pytest.mark.parametrize("axis", ["x", "y", "z"])
def test_point_3d_rejects_non_finite_coordinates(axis, coordinate):
    values = {"x": 0, "y": 0, "z": 0}
    values[axis] = coordinate

    with pytest.raises(ValidationError):
        Point3D(**values)


@pytest.mark.parametrize("coordinate", [1_000_001, -1_000_001])
@pytest.mark.parametrize("axis", ["x", "y", "z"])
def test_point_3d_rejects_coordinates_outside_bounds(axis, coordinate):
    values = {"x": 0, "y": 0, "z": 0}
    values[axis] = coordinate

    with pytest.raises(ValidationError):
        Point3D(**values)


def test_point_3d_is_immutable():
    point = Point3D(x=1, y=2, z=3)

    with pytest.raises(ValidationError):
        point.x = 10


def test_mesh_accepts_valid_triangle():
    mesh = make_mesh()

    assert len(mesh.vertices) == 3
    assert mesh.faces == ((0, 1, 2),)


@pytest.mark.parametrize(
    "face",
    [
        (0, 1),
        (0, 1, 2, 0),
        (0, 0, 1),
        (0, 1, 1),
    ],
)
def test_mesh_rejects_invalid_face_shapes_or_repeated_indices(face):
    with pytest.raises(ValidationError):
        make_mesh(faces=(face,))


@pytest.mark.parametrize(
    "face",
    [
        (-1, 1, 2),
        (0, 1, 3),
        (0, 2, 100),
    ],
)
def test_mesh_rejects_out_of_range_indices(face):
    with pytest.raises(ValidationError):
        make_mesh(faces=(face,))


@pytest.mark.parametrize(
    "face",
    [
        (False, 1, 2),
        (0, True, 2),
        (0, 1, False),
    ],
)
def test_mesh_rejects_boolean_indices(face):
    with pytest.raises(ValidationError):
        make_mesh(faces=(face,))


def test_mesh_rejects_collinear_triangle():
    vertices = (
        {"x": 0, "y": 0, "z": 0},
        {"x": 1, "y": 1, "z": 1},
        {"x": 2, "y": 2, "z": 2},
    )

    with pytest.raises(ValidationError, match="degenerate"):
        make_mesh(vertices=vertices)


def test_mesh_accepts_small_non_degenerate_triangle():
    vertices = (
        {"x": 0, "y": 0, "z": 0},
        {"x": 1e-7, "y": 0, "z": 0},
        {"x": 0, "y": 1e-7, "z": 0},
    )

    mesh = make_mesh(vertices=vertices)

    assert len(mesh.faces) == 1


def test_mesh_rejects_coincident_triangle_vertices():
    vertices = (
        {"x": 0, "y": 0, "z": 0},
        {"x": 0, "y": 0, "z": 0},
        {"x": 0, "y": 1, "z": 0},
    )

    with pytest.raises(ValidationError, match="degenerate"):
        make_mesh(vertices=vertices)


def test_mesh_rejects_too_few_vertices():
    with pytest.raises(ValidationError):
        make_mesh(vertices=VALID_VERTICES[:2])


def test_mesh_rejects_empty_faces():
    with pytest.raises(ValidationError):
        make_mesh(faces=())


def test_mesh_rejects_non_sequence_faces():
    with pytest.raises(ValidationError):
        make_mesh(faces="not-faces")


def test_mesh_is_immutable():
    mesh = make_mesh()

    with pytest.raises(ValidationError):
        mesh.faces = ((0, 2, 1),)


def test_mesh_supports_multiple_triangles_sharing_vertices():
    vertices = (
        {"x": 0, "y": 0, "z": 0},
        {"x": 1, "y": 0, "z": 0},
        {"x": 1, "y": 1, "z": 0},
        {"x": 0, "y": 1, "z": 0},
    )

    mesh = make_mesh(vertices=vertices, faces=((0, 1, 2), (0, 2, 3)))

    assert len(mesh.faces) == 2


def test_building_element_normalizes_text():
    element = make_element(name="  Wall A  ", level="  Level 1 ", material=" Concrete ")

    assert element.name == "Wall A"
    assert element.level == "Level 1"
    assert element.material == "Concrete"


@pytest.mark.parametrize("field", ["name", "level", "material"])
def test_building_element_rejects_blank_text(field):
    values = {
        "element_type": ConstructionElementType.WALL,
        "name": "Wall A",
        "mesh": make_mesh(),
    }
    values[field] = "   "

    with pytest.raises(ValidationError):
        BuildingElement3D(**values)


def test_building_element_generates_stable_identity():
    element = make_element()

    assert element.element_id is not None
    assert element.source_element_id is None


def test_building_element_preserves_source_construction_identity():
    source_id = uuid4()
    element = make_element(source_element_id=source_id)

    assert element.source_element_id == source_id


def test_building_element_is_immutable():
    element = make_element()

    with pytest.raises(ValidationError):
        element.name = "Changed"


def test_building_model_accepts_millimetres():
    model = make_model()

    assert model.unit == Geometry3DUnit.MILLIMETRES
    assert len(model.elements) == 1


def test_building_model_accepts_metres():
    model = make_model(unit=Geometry3DUnit.METRES)

    assert model.unit == Geometry3DUnit.METRES


def test_building_model_normalizes_name():
    model = make_model(name="  Building B  ")

    assert model.name == "Building B"


def test_building_model_rejects_blank_name():
    with pytest.raises(ValidationError):
        make_model(name="   ")


def test_building_model_rejects_empty_elements():
    with pytest.raises(ValidationError):
        make_model(elements=())


def test_building_model_rejects_duplicate_element_ids():
    shared_id = uuid4()
    first = make_element(element_id=shared_id, name="Wall 1")
    second = make_element(element_id=shared_id, name="Wall 2")

    with pytest.raises(ValidationError, match="unique"):
        make_model(elements=(first, second))


def test_building_model_allows_distinct_element_ids():
    first = make_element(name="Wall 1")
    second = make_element(name="Wall 2")

    model = make_model(elements=(first, second))

    assert len(model.elements) == 2


def test_building_model_is_immutable():
    model = make_model()

    with pytest.raises(ValidationError):
        model.name = "Changed"


def test_building_model_json_round_trip():
    model = make_model()
    restored = BuildingModel3D.model_validate_json(model.model_dump_json())

    assert restored == model


def test_mesh_json_round_trip():
    mesh = make_mesh()
    restored = Mesh3D.model_validate_json(mesh.model_dump_json())

    assert restored == mesh


def test_building_model_rejects_unknown_fields():
    values = {
        "name": "Building A",
        "unit": "mm",
        "elements": (make_element(),),
        "unexpected": "not allowed",
    }

    with pytest.raises(ValidationError):
        BuildingModel3D(**values)


def test_mesh_rejects_unknown_fields():
    with pytest.raises(ValidationError):
        Mesh3D(
            vertices=VALID_VERTICES,
            faces=VALID_FACES,
            unexpected=True,
        )


def test_mesh_rejects_too_many_vertices():
    vertices = tuple({"x": index, "y": 0, "z": 0} for index in range(10_001))

    with pytest.raises(ValidationError):
        make_mesh(vertices=vertices)


def test_mesh_rejects_too_many_faces():
    faces = ((0, 1, 2),) * 20_001

    with pytest.raises(ValidationError):
        make_mesh(faces=faces)


def test_building_model_rejects_too_many_elements():
    elements = tuple(make_element(name=f"Wall {index}") for index in range(1_001))

    with pytest.raises(ValidationError):
        make_model(elements=elements)


def test_building_model_rejects_unsupported_coordinate_unit():
    with pytest.raises(ValidationError):
        make_model(unit="feet")
