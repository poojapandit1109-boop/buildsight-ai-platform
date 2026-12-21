from uuid import uuid4

import pytest
from pydantic import ValidationError

from buildsight.estimation import (
    ElementQuantity,
    MeshVolumeResult,
    QuantityAggregate,
    QuantityTakeoffReport,
    VolumeStatus,
    calculate_mesh_surface_area,
    calculate_mesh_volume,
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


def make_mesh(
    vertices=TETRAHEDRON_VERTICES,
    faces=TETRAHEDRON_FACES,
):
    return Mesh3D(vertices=vertices, faces=faces)


def make_element(
    *,
    name="External wall",
    element_type=ConstructionElementType.WALL,
    material="Concrete",
    mesh=None,
):
    return BuildingElement3D(
        element_type=element_type,
        name=name,
        level="Level 1",
        material=material,
        mesh=mesh or make_mesh(),
    )


def make_model(
    *,
    elements=None,
    unit=Geometry3DUnit.MILLIMETRES,
):
    return BuildingModel3D(
        name="Test Building",
        unit=unit,
        elements=elements or (make_element(),),
    )


def test_surface_area_calculates_single_right_triangle():
    mesh = Mesh3D(
        vertices=(
            Point3D(x=0, y=0, z=0),
            Point3D(x=1, y=0, z=0),
            Point3D(x=0, y=1, z=0),
        ),
        faces=((0, 1, 2),),
    )

    assert calculate_mesh_surface_area(mesh) == pytest.approx(0.5)


def test_surface_area_calculates_tetrahedron():
    expected = (3 + 3**0.5) / 2

    assert calculate_mesh_surface_area(make_mesh()) == pytest.approx(expected)


def test_surface_area_accepts_open_mesh():
    mesh = Mesh3D(
        vertices=(
            Point3D(x=0, y=0, z=0),
            Point3D(x=1, y=0, z=0),
            Point3D(x=0, y=1, z=0),
        ),
        faces=((0, 1, 2),),
    )

    assert calculate_mesh_surface_area(mesh) == pytest.approx(0.5)


def test_surface_area_rejects_wrong_input_type():
    with pytest.raises(TypeError, match="Mesh3D"):
        calculate_mesh_surface_area("not a mesh")


def test_volume_calculates_closed_tetrahedron():
    result = calculate_mesh_volume(make_mesh())

    assert result.status == VolumeStatus.AVAILABLE
    assert result.volume == pytest.approx(1 / 6)


def test_volume_is_independent_of_global_face_orientation():
    reversed_faces = tuple((face[0], face[2], face[1]) for face in TETRAHEDRON_FACES)

    result = calculate_mesh_volume(make_mesh(faces=reversed_faces))

    assert result.status == VolumeStatus.AVAILABLE
    assert result.volume == pytest.approx(1 / 6)


def test_volume_reports_open_mesh():
    mesh = Mesh3D(
        vertices=(
            Point3D(x=0, y=0, z=0),
            Point3D(x=1, y=0, z=0),
            Point3D(x=0, y=1, z=0),
        ),
        faces=((0, 1, 2),),
    )

    result = calculate_mesh_volume(mesh)

    assert result.volume is None
    assert result.status == VolumeStatus.OPEN_MESH


def test_volume_reports_non_manifold_edge():
    vertices = (
        Point3D(x=0, y=0, z=0),
        Point3D(x=1, y=0, z=0),
        Point3D(x=0, y=1, z=0),
        Point3D(x=0, y=0, z=1),
        Point3D(x=0, y=-1, z=0),
    )
    faces = (
        (0, 1, 2),
        (1, 0, 3),
        (0, 1, 4),
    )

    result = calculate_mesh_volume(make_mesh(vertices, faces))

    assert result.volume is None
    assert result.status == VolumeStatus.NON_MANIFOLD


def test_volume_reports_pinched_vertex_as_non_manifold():
    # Two closed tetrahedra share only vertex 0. Every edge still has
    # exactly two incident faces, but the shared vertex has two separate
    # cycles in its vertex link.
    second_vertices = (
        Point3D(x=3, y=0, z=0),
        Point3D(x=3, y=1, z=0),
        Point3D(x=3, y=0, z=1),
    )
    vertices = TETRAHEDRON_VERTICES + second_vertices
    second_faces = (
        (0, 5, 4),
        (0, 4, 6),
        (0, 6, 5),
        (4, 5, 6),
    )
    faces = TETRAHEDRON_FACES + second_faces

    result = calculate_mesh_volume(make_mesh(vertices, faces))

    assert result.volume is None
    assert result.status == VolumeStatus.NON_MANIFOLD


def test_volume_reports_inconsistent_face_orientation():
    faces = list(TETRAHEDRON_FACES)
    faces[0] = (faces[0][0], faces[0][2], faces[0][1])

    result = calculate_mesh_volume(make_mesh(faces=tuple(faces)))

    assert result.volume is None
    assert result.status == VolumeStatus.INCONSISTENT_ORIENTATION


def test_volume_reports_disconnected_closed_shells():
    second_vertices = tuple(
        Point3D(x=point.x + 3, y=point.y, z=point.z) for point in TETRAHEDRON_VERTICES
    )
    vertices = TETRAHEDRON_VERTICES + second_vertices
    faces = TETRAHEDRON_FACES + tuple(
        tuple(index + 4 for index in face) for face in TETRAHEDRON_FACES
    )

    result = calculate_mesh_volume(make_mesh(vertices, faces))

    assert result.volume is None
    assert result.status == VolumeStatus.DISCONNECTED


def test_volume_rejects_wrong_input_type():
    with pytest.raises(TypeError, match="Mesh3D"):
        calculate_mesh_volume(None)


def test_mesh_volume_result_is_immutable():
    result = calculate_mesh_volume(make_mesh())

    with pytest.raises(ValidationError):
        result.volume = 10


def test_mesh_volume_result_rejects_negative_volume():
    with pytest.raises(ValidationError):
        MeshVolumeResult(volume=-1, status=VolumeStatus.AVAILABLE)


@pytest.mark.parametrize(
    "value",
    [True, float("nan"), float("inf"), float("-inf"), 10**400],
)
def test_mesh_volume_result_rejects_invalid_volume_values(value):
    with pytest.raises(ValidationError):
        MeshVolumeResult(volume=value, status=VolumeStatus.AVAILABLE)


@pytest.mark.parametrize(
    ("volume", "status"),
    [
        (None, VolumeStatus.AVAILABLE),
        (0.0, VolumeStatus.AVAILABLE),
        (1.0, VolumeStatus.OPEN_MESH),
        (1.0, VolumeStatus.NON_MANIFOLD),
    ],
)
def test_mesh_volume_result_rejects_inconsistent_status(volume, status):
    with pytest.raises(ValidationError):
        MeshVolumeResult(volume=volume, status=status)


def test_element_quantity_rejects_inconsistent_volume_status():
    valid = calculate_quantity_takeoff(make_model()).element_quantities[0]
    invalid = valid.model_dump()
    invalid["volume"] = None
    invalid["volume_status"] = VolumeStatus.AVAILABLE

    with pytest.raises(ValidationError):
        ElementQuantity.model_validate(invalid)


def test_element_quantity_rejects_volume_for_unavailable_status():
    valid = calculate_quantity_takeoff(make_model()).element_quantities[0]
    invalid = valid.model_dump()
    invalid["volume_status"] = VolumeStatus.OPEN_MESH

    with pytest.raises(ValidationError):
        ElementQuantity.model_validate(invalid)


def test_quantity_aggregate_rejects_inconsistent_volume_completeness():
    valid = calculate_quantity_takeoff(make_model()).aggregates[0]
    invalid = valid.model_dump()
    invalid["volume_complete"] = False

    with pytest.raises(ValidationError):
        QuantityAggregate.model_validate(invalid)


def test_quantity_aggregate_rejects_missing_volume_when_complete():
    valid = calculate_quantity_takeoff(make_model()).aggregates[0]
    invalid = valid.model_dump()
    invalid["volume"] = None

    with pytest.raises(ValidationError):
        QuantityAggregate.model_validate(invalid)


def test_report_rejects_element_count_mismatch():
    valid = calculate_quantity_takeoff(make_model())
    invalid = valid.model_dump()
    invalid["element_count"] = 2

    with pytest.raises(ValidationError):
        QuantityTakeoffReport.model_validate(invalid)


def test_report_rejects_aggregate_count_mismatch():
    valid = calculate_quantity_takeoff(make_model())
    invalid = valid.model_dump()
    invalid["aggregates"][0]["element_count"] = 2

    with pytest.raises(ValidationError):
        QuantityTakeoffReport.model_validate(invalid)


def test_element_quantity_rejects_non_finite_surface_area():
    with pytest.raises(ValidationError):
        ElementQuantity(
            element_id=uuid4(),
            element_name="Wall",
            element_type=ConstructionElementType.WALL,
            surface_area=float("inf"),
            volume=None,
            volume_status=VolumeStatus.OPEN_MESH,
            area_unit="mm²",
            volume_unit="mm³",
        )


def test_takeoff_calculates_element_quantities():
    model = make_model()

    report = calculate_quantity_takeoff(model)

    assert report.element_count == 1
    assert len(report.element_quantities) == 1

    quantity = report.element_quantities[0]

    assert quantity.element_id == model.elements[0].element_id
    assert quantity.element_name == "External wall"
    assert quantity.element_type == ConstructionElementType.WALL
    assert quantity.material == "Concrete"
    assert quantity.surface_area == pytest.approx((3 + 3**0.5) / 2)
    assert quantity.volume == pytest.approx(1 / 6)
    assert quantity.volume_status == VolumeStatus.AVAILABLE
    assert quantity.area_unit == "mm²"
    assert quantity.volume_unit == "mm³"


def test_takeoff_uses_model_metres_unit():
    report = calculate_quantity_takeoff(make_model(unit=Geometry3DUnit.METRES))

    quantity = report.element_quantities[0]

    assert quantity.area_unit == "m²"
    assert quantity.volume_unit == "m³"


def test_takeoff_preserves_source_element_identity():
    source_id = uuid4()
    element = make_element()
    element = element.model_copy(update={"source_element_id": source_id})

    report = calculate_quantity_takeoff(make_model(elements=(element,)))

    assert report.element_quantities[0].source_element_id == source_id


def test_report_rejects_aggregate_surface_area_mismatch():
    valid = calculate_quantity_takeoff(make_model())
    invalid = valid.model_dump()
    invalid["aggregates"][0]["surface_area"] += 1.0

    with pytest.raises(ValidationError):
        QuantityTakeoffReport.model_validate(invalid)


def test_report_rejects_aggregate_volume_mismatch():
    valid = calculate_quantity_takeoff(make_model())
    invalid = valid.model_dump()
    invalid["aggregates"][0]["volume"] += 1.0

    with pytest.raises(ValidationError):
        QuantityTakeoffReport.model_validate(invalid)


def test_report_rejects_aggregate_group_mismatch():
    valid = calculate_quantity_takeoff(make_model())
    invalid = valid.model_dump()
    invalid["aggregates"][0]["material"] = "Incorrect material"

    with pytest.raises(ValidationError):
        QuantityTakeoffReport.model_validate(invalid)


def test_takeoff_aggregates_same_type_and_material():
    elements = (
        make_element(name="Wall A"),
        make_element(name="Wall B"),
    )

    report = calculate_quantity_takeoff(make_model(elements=elements))

    assert len(report.aggregates) == 1

    aggregate = report.aggregates[0]

    assert aggregate.element_type == ConstructionElementType.WALL
    assert aggregate.material == "Concrete"
    assert aggregate.element_count == 2
    assert aggregate.surface_area == pytest.approx(2 * (3 + 3**0.5) / 2)
    assert aggregate.volume == pytest.approx(1 / 3)
    assert aggregate.volume_complete is True


def test_takeoff_keeps_different_materials_in_separate_aggregates():
    elements = (
        make_element(name="Wall A", material="Concrete"),
        make_element(name="Wall B", material="Brick"),
    )

    report = calculate_quantity_takeoff(make_model(elements=elements))

    assert len(report.aggregates) == 2
    assert {item.material for item in report.aggregates} == {
        "Concrete",
        "Brick",
    }


def test_takeoff_keeps_missing_material_as_separate_group():
    elements = (
        make_element(name="Wall A", material=None),
        make_element(name="Wall B", material="Concrete"),
    )

    report = calculate_quantity_takeoff(make_model(elements=elements))

    assert len(report.aggregates) == 2
    assert {item.material for item in report.aggregates} == {
        None,
        "Concrete",
    }


def test_takeoff_reports_incomplete_volume_for_open_mesh():
    open_mesh = Mesh3D(
        vertices=(
            Point3D(x=0, y=0, z=0),
            Point3D(x=1, y=0, z=0),
            Point3D(x=0, y=1, z=0),
        ),
        faces=((0, 1, 2),),
    )

    report = calculate_quantity_takeoff(make_model(elements=(make_element(mesh=open_mesh),)))

    assert report.element_quantities[0].volume is None
    assert report.total_volume is None
    assert report.aggregates[0].volume is None
    assert report.aggregates[0].volume_complete is False


def test_takeoff_reports_total_surface_area():
    elements = (
        make_element(name="Wall A"),
        make_element(name="Wall B"),
    )

    report = calculate_quantity_takeoff(make_model(elements=elements))

    assert report.total_surface_area == pytest.approx(2 * (3 + 3**0.5) / 2)


def test_takeoff_reports_total_volume_when_all_meshes_are_closed():
    elements = (
        make_element(name="Wall A"),
        make_element(name="Wall B"),
    )

    report = calculate_quantity_takeoff(make_model(elements=elements))

    assert report.total_volume == pytest.approx(1 / 3)


def test_takeoff_preserves_element_order():
    elements = (
        make_element(name="First"),
        make_element(name="Second"),
        make_element(name="Third"),
    )

    report = calculate_quantity_takeoff(make_model(elements=elements))

    assert [item.element_name for item in report.element_quantities] == [
        "First",
        "Second",
        "Third",
    ]


def test_takeoff_report_is_immutable():
    report = calculate_quantity_takeoff(make_model())

    with pytest.raises(ValidationError):
        report.building_name = "Changed"


def test_takeoff_does_not_mutate_source_model():
    model = make_model()
    original = model.model_dump()

    calculate_quantity_takeoff(model)

    assert model.model_dump() == original


def test_takeoff_report_supports_json_round_trip():
    report = calculate_quantity_takeoff(make_model())

    restored = QuantityTakeoffReport.model_validate_json(report.model_dump_json())

    assert restored == report


def test_takeoff_rejects_wrong_model_type():
    with pytest.raises(TypeError, match="BuildingModel3D"):
        calculate_quantity_takeoff("not a building model")
