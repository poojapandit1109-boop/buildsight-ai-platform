from __future__ import annotations

from uuid import uuid4

import pytest
from pydantic import ValidationError

from buildsight.digital_twin.wall_bim import (
    WallBIMGenerationRequest,
    generate_wall_bim_element,
)
from buildsight.geometry.construction_elements import (
    ConstructionElement,
    ConstructionElementSource,
    ConstructionElementType,
    ConstructionGeometryType,
)
from buildsight.geometry.model_3d import Geometry3DUnit
from buildsight.ingestion.schemas import DrawingGeometryPrimitive


def make_wall(
    *,
    geometry_type: ConstructionGeometryType = ConstructionGeometryType.LINE,
    element_type: ConstructionElementType = ConstructionElementType.WALL,
) -> ConstructionElement:
    return ConstructionElement(
        element_id=uuid4(),
        element_type=element_type,
        name="External wall",
        page_number=2,
        geometry_index=3,
        geometry_type=geometry_type,
        source=ConstructionElementSource.IMPORTED,
        level="Level 1",
        material="Concrete",
    )


def make_geometry(
    *,
    geometry_type: str = "line",
    x1: float = 0,
    y1: float = 0,
    x2: float = 4000,
    y2: float = 0,
) -> DrawingGeometryPrimitive:
    return DrawingGeometryPrimitive(
        geometry_type=geometry_type,
        x1=x1,
        y1=y1,
        x2=x2,
        y2=y2,
    )


def make_request(**overrides) -> WallBIMGenerationRequest:
    values = {
        "source_element": make_wall(),
        "source_geometry": make_geometry(),
        "unit": Geometry3DUnit.MILLIMETRES,
        "thickness": 200,
        "height": 3000,
        "base_elevation": 0,
        "model_units_per_drawing_unit": 1,
    }
    values.update(overrides)
    return WallBIMGenerationRequest(**values)


def test_generates_closed_wall_mesh_with_expected_topology():
    result = generate_wall_bim_element(make_request())

    mesh = result.building_element.mesh

    assert len(mesh.vertices) == 8
    assert len(mesh.faces) == 12
    assert all(len(face) == 3 for face in mesh.faces)


def test_mesh_face_normals_point_outward():
    result = generate_wall_bim_element(make_request())
    mesh = result.building_element.mesh

    center = tuple(
        sum(getattr(point, axis) for point in mesh.vertices) / len(mesh.vertices)
        for axis in ("x", "y", "z")
    )

    for face in mesh.faces:
        a, b, c = (mesh.vertices[index] for index in face)

        ab = (b.x - a.x, b.y - a.y, b.z - a.z)
        ac = (c.x - a.x, c.y - a.y, c.z - a.z)

        normal = (
            ab[1] * ac[2] - ab[2] * ac[1],
            ab[2] * ac[0] - ab[0] * ac[2],
            ab[0] * ac[1] - ab[1] * ac[0],
        )

        face_center = (
            (a.x + b.x + c.x) / 3,
            (a.y + b.y + c.y) / 3,
            (a.z + b.z + c.z) / 3,
        )

        outward = tuple(face_center[i] - center[i] for i in range(3))
        assert sum(normal[i] * outward[i] for i in range(3)) > 0


def test_generates_expected_horizontal_wall_coordinates():
    result = generate_wall_bim_element(make_request())

    vertices = result.building_element.mesh.vertices

    assert [(point.x, point.y, point.z) for point in vertices] == [
        (0, 100, 0),
        (4000, 100, 0),
        (4000, -100, 0),
        (0, -100, 0),
        (0, 100, 3000),
        (4000, 100, 3000),
        (4000, -100, 3000),
        (0, -100, 3000),
    ]


def test_generates_vertical_axis_wall_with_correct_thickness_direction():
    request = make_request(
        source_geometry=make_geometry(x1=100, y1=200, x2=100, y2=1200),
    )

    result = generate_wall_bim_element(request)
    vertices = result.building_element.mesh.vertices

    assert vertices[0].x == pytest.approx(0)
    assert vertices[0].y == pytest.approx(200)
    assert vertices[2].x == pytest.approx(200)
    assert vertices[2].y == pytest.approx(1200)


def test_applies_explicit_drawing_to_model_scale():
    request = make_request(model_units_per_drawing_unit=0.001)

    result = generate_wall_bim_element(request)
    vertices = result.building_element.mesh.vertices

    assert vertices[1].x == pytest.approx(4)
    assert vertices[0].y == pytest.approx(100)
    assert vertices[4].z == pytest.approx(3000)


def test_applies_explicit_base_elevation():
    result = generate_wall_bim_element(make_request(base_elevation=250, height=3000))

    vertices = result.building_element.mesh.vertices

    assert vertices[0].z == 250
    assert vertices[4].z == 3250


def test_preserves_source_identity_and_traceability():
    wall = make_wall()
    result = generate_wall_bim_element(make_request(source_element=wall))

    assert result.source_element_id == wall.element_id
    assert result.building_element.source_element_id == wall.element_id
    assert result.source_page_number == 2
    assert result.source_geometry_index == 3


def test_preserves_wall_metadata():
    result = generate_wall_bim_element(make_request())

    assert result.building_element.name == "External wall"
    assert result.building_element.level == "Level 1"
    assert result.building_element.material == "Concrete"
    assert result.building_element.element_type == ConstructionElementType.WALL


def test_preserves_explicit_model_unit():
    request = make_request(unit=Geometry3DUnit.METRES)

    result = generate_wall_bim_element(request)

    assert result.unit == Geometry3DUnit.METRES


def test_generation_is_deterministic_for_the_same_request():
    request = make_request()
    first = generate_wall_bim_element(request)
    second = generate_wall_bim_element(request)

    assert first.building_element.mesh == second.building_element.mesh
    assert first.source_element_id == second.source_element_id
    assert first.source_geometry_index == second.source_geometry_index
    assert first.unit == second.unit


def test_rejects_non_wall_construction_element():
    floor = make_wall(
        element_type=ConstructionElementType.FLOOR,
        geometry_type=ConstructionGeometryType.RECTANGLE,
    )

    with pytest.raises(ValidationError, match="requires a WALL"):
        make_request(source_element=floor)


def test_rejects_rectangle_based_construction_element():
    with pytest.raises(ValidationError, match="requires a line-based"):
        make_request(source_element=make_wall(geometry_type=ConstructionGeometryType.RECTANGLE))


def test_rejects_rectangle_source_geometry():
    rectangle = make_geometry(
        geometry_type="rectangle",
        x1=0,
        y1=0,
        x2=4000,
        y2=200,
    )

    with pytest.raises(ValidationError, match="must be a line"):
        make_request(source_geometry=rectangle)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("thickness", 0),
        ("thickness", -1),
        ("height", 0),
        ("height", -1),
        ("model_units_per_drawing_unit", 0),
        ("model_units_per_drawing_unit", -1),
    ],
)
def test_rejects_non_positive_dimensions_and_scale(field, value):
    with pytest.raises(ValidationError):
        make_request(**{field: value})


@pytest.mark.parametrize(
    "field",
    [
        "thickness",
        "height",
        "base_elevation",
        "model_units_per_drawing_unit",
    ],
)
def test_rejects_boolean_numeric_inputs(field):
    with pytest.raises(ValidationError):
        make_request(**{field: True})


def test_rejects_non_finite_dimensions():
    with pytest.raises(ValidationError):
        make_request(thickness=float("inf"))

    with pytest.raises(ValidationError):
        make_request(height=float("nan"))


def test_rejects_mesh_coordinates_outside_supported_3d_bounds():
    request = make_request(
        source_geometry=make_geometry(x1=999999, x2=1000000),
        model_units_per_drawing_unit=100,
    )

    with pytest.raises(ValidationError):
        generate_wall_bim_element(request)


def test_rejects_top_elevation_outside_supported_3d_bounds():
    request = make_request(
        base_elevation=999999,
        height=100,
    )

    with pytest.raises(ValidationError):
        generate_wall_bim_element(request)


def test_rejects_wrong_request_object():
    with pytest.raises(TypeError, match="WallBIMGenerationRequest"):
        generate_wall_bim_element({})


def test_result_does_not_modify_source_element():
    wall = make_wall()
    original = wall.model_dump()

    generate_wall_bim_element(make_request(source_element=wall))

    assert wall.model_dump() == original
