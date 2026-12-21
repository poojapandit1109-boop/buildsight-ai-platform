from uuid import uuid4

import pytest
from pydantic import ValidationError

from buildsight.digital_twin.building_spatial_validation import (
    BuildingSpatialBounds,
    BuildingSpatialValidationReport,
    ElementBoundingBox3D,
    SpatialFindingCode,
    SpatialFindingSeverity,
    SpatialValidationFinding,
    validate_building_spatial,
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
    name="Wall",
    x=0.0,
    y=0.0,
    z=0.0,
    width=1.0,
    depth=1.0,
    height=1.0,
):
    vertices = (
        Point3D(x=x, y=y, z=z),
        Point3D(x=x + width, y=y, z=z),
        Point3D(x=x + width, y=y + depth, z=z),
        Point3D(x=x, y=y + depth, z=z),
        Point3D(x=x, y=y, z=z + height),
        Point3D(x=x + width, y=y, z=z + height),
        Point3D(x=x + width, y=y + depth, z=z + height),
        Point3D(x=x, y=y + depth, z=z + height),
    )

    faces = (
        (0, 2, 1),
        (0, 3, 2),
        (4, 5, 6),
        (4, 6, 7),
        (0, 1, 5),
        (0, 5, 4),
        (1, 2, 6),
        (1, 6, 5),
        (2, 3, 7),
        (2, 7, 6),
        (3, 0, 4),
        (3, 4, 7),
    )

    return BuildingElement3D(
        element_id=uuid4(),
        source_element_id=uuid4(),
        element_type=ConstructionElementType.WALL,
        name=name,
        level="Level 1",
        material="Concrete",
        mesh=Mesh3D(vertices=vertices, faces=faces),
    )


def make_bounds(
    *,
    minimum=(-10.0, -10.0, -10.0),
    maximum=(10.0, 10.0, 10.0),
):
    return BuildingSpatialBounds(
        minimum=Point3D(x=minimum[0], y=minimum[1], z=minimum[2]),
        maximum=Point3D(x=maximum[0], y=maximum[1], z=maximum[2]),
    )


def make_model(*elements, unit=Geometry3DUnit.MILLIMETRES):
    return BuildingModel3D(
        name="Test building",
        unit=unit,
        elements=tuple(elements),
    )


def findings_with_code(report, code):
    return tuple(finding for finding in report.findings if finding.code == code)


def test_calculates_element_aabb_from_all_mesh_vertices():
    element = make_element(
        name="External wall",
        x=2,
        y=-3,
        z=4,
        width=5,
        depth=6,
        height=7,
    )

    report = validate_building_spatial(make_model(element), make_bounds())

    assert len(report.element_bounds) == 1

    extent = report.element_bounds[0]

    assert extent.element_id == element.element_id
    assert extent.element_name == "External wall"
    assert extent.minimum == Point3D(x=2, y=-3, z=4)
    assert extent.maximum == Point3D(x=7, y=3, z=11)


def test_report_preserves_model_identity_unit_and_explicit_bounds():
    element = make_element()
    model = make_model(element, unit=Geometry3DUnit.METRES)
    bounds = make_bounds()

    report = validate_building_spatial(model, bounds)

    assert report.model_id == model.model_id
    assert report.unit == Geometry3DUnit.METRES
    assert report.building_bounds == bounds
    assert report.tolerance == 0.0


def test_element_inside_building_bounds_produces_valid_report():
    element = make_element(x=-2, y=-3, z=-4)

    report = validate_building_spatial(make_model(element), make_bounds())

    assert report.findings == ()
    assert report.has_errors is False
    assert report.is_valid is True


@pytest.mark.parametrize(
    ("x", "y", "z"),
    [
        (-11, 0, 0),
        (10, 0, 0),
        (0, -11, 0),
        (0, 10, 0),
        (0, 0, -11),
        (0, 0, 10),
    ],
)
def test_detects_elements_outside_each_building_boundary(x, y, z):
    element = make_element(x=x, y=y, z=z)

    report = validate_building_spatial(make_model(element), make_bounds())

    findings = findings_with_code(
        report,
        SpatialFindingCode.ELEMENT_OUT_OF_BOUNDS,
    )

    assert len(findings) == 1
    assert findings[0].severity == SpatialFindingSeverity.ERROR
    assert findings[0].element_ids == (element.element_id,)
    assert report.has_errors is True
    assert report.is_valid is False


def test_element_exactly_on_building_boundary_is_inside():
    element = make_element(x=9, y=0, z=0)

    report = validate_building_spatial(make_model(element), make_bounds())

    assert (
        findings_with_code(
            report,
            SpatialFindingCode.ELEMENT_OUT_OF_BOUNDS,
        )
        == ()
    )


def test_tolerance_allows_small_boundary_excursion():
    element = make_element(x=9.05)

    report = validate_building_spatial(
        make_model(element),
        make_bounds(),
        tolerance=0.1,
    )

    assert (
        findings_with_code(
            report,
            SpatialFindingCode.ELEMENT_OUT_OF_BOUNDS,
        )
        == ()
    )


def test_excursion_beyond_tolerance_is_an_error():
    element = make_element(x=9.2)

    report = validate_building_spatial(
        make_model(element),
        make_bounds(),
        tolerance=0.1,
    )

    assert (
        len(
            findings_with_code(
                report,
                SpatialFindingCode.ELEMENT_OUT_OF_BOUNDS,
            )
        )
        == 1
    )


def test_positive_volume_aabb_overlap_is_a_potential_collision_warning():
    first = make_element(name="Wall A")
    second = make_element(name="Wall B", x=0.5)

    report = validate_building_spatial(
        make_model(first, second),
        make_bounds(),
    )

    findings = findings_with_code(
        report,
        SpatialFindingCode.POTENTIAL_ELEMENT_OVERLAP,
    )

    assert len(findings) == 1
    assert findings[0].severity == SpatialFindingSeverity.WARNING
    assert findings[0].element_ids == (first.element_id, second.element_id)
    assert "potential collision" in findings[0].message
    assert report.has_errors is False
    assert report.is_valid is True


def test_face_to_face_contact_is_informational_not_collision():
    first = make_element(name="Wall A")
    second = make_element(name="Wall B", x=1.0)

    report = validate_building_spatial(
        make_model(first, second),
        make_bounds(),
    )

    assert (
        findings_with_code(
            report,
            SpatialFindingCode.POTENTIAL_ELEMENT_OVERLAP,
        )
        == ()
    )

    contacts = findings_with_code(
        report,
        SpatialFindingCode.ELEMENT_BOUNDARY_CONTACT,
    )

    assert len(contacts) == 1
    assert contacts[0].severity == SpatialFindingSeverity.INFO
    assert contacts[0].element_ids == (first.element_id, second.element_id)


def test_edge_to_edge_contact_is_informational():
    first = make_element(name="Element A")
    second = make_element(name="Element B", x=1.0, y=1.0)

    report = validate_building_spatial(
        make_model(first, second),
        make_bounds(),
    )

    assert (
        len(
            findings_with_code(
                report,
                SpatialFindingCode.ELEMENT_BOUNDARY_CONTACT,
            )
        )
        == 1
    )


def test_corner_to_corner_contact_is_informational():
    first = make_element(name="Element A")
    second = make_element(name="Element B", x=1.0, y=1.0, z=1.0)

    report = validate_building_spatial(
        make_model(first, second),
        make_bounds(),
    )

    assert (
        len(
            findings_with_code(
                report,
                SpatialFindingCode.ELEMENT_BOUNDARY_CONTACT,
            )
        )
        == 1
    )


def test_gap_within_tolerance_is_reported_as_near_contact():
    first = make_element(name="Element A")
    second = make_element(name="Element B", x=1.05)

    report = validate_building_spatial(
        make_model(first, second),
        make_bounds(),
        tolerance=0.1,
    )

    assert (
        findings_with_code(
            report,
            SpatialFindingCode.POTENTIAL_ELEMENT_OVERLAP,
        )
        == ()
    )

    assert (
        len(
            findings_with_code(
                report,
                SpatialFindingCode.ELEMENT_BOUNDARY_CONTACT,
            )
        )
        == 1
    )


def test_gap_larger_than_tolerance_produces_no_pair_finding():
    first = make_element(name="Element A")
    second = make_element(name="Element B", x=1.2)

    report = validate_building_spatial(
        make_model(first, second),
        make_bounds(),
        tolerance=0.1,
    )

    assert (
        findings_with_code(
            report,
            SpatialFindingCode.POTENTIAL_ELEMENT_OVERLAP,
        )
        == ()
    )

    assert (
        findings_with_code(
            report,
            SpatialFindingCode.ELEMENT_BOUNDARY_CONTACT,
        )
        == ()
    )


def test_tolerance_does_not_hide_positive_overlap_on_all_axes():
    first = make_element(name="Element A")
    second = make_element(
        name="Element B",
        x=0.2,
        y=0.2,
        z=0.2,
    )

    report = validate_building_spatial(
        make_model(first, second),
        make_bounds(),
        tolerance=0.1,
    )

    assert (
        len(
            findings_with_code(
                report,
                SpatialFindingCode.POTENTIAL_ELEMENT_OVERLAP,
            )
        )
        == 1
    )


def test_multiple_elements_generate_deterministic_pair_order():
    first = make_element(name="First")
    second = make_element(name="Second", x=0.5)
    third = make_element(name="Third", x=0.75)

    report = validate_building_spatial(
        make_model(first, second, third),
        make_bounds(),
    )

    overlap_findings = findings_with_code(
        report,
        SpatialFindingCode.POTENTIAL_ELEMENT_OVERLAP,
    )

    assert len(overlap_findings) == 3
    assert overlap_findings[0].element_ids == (
        first.element_id,
        second.element_id,
    )
    assert overlap_findings[1].element_ids == (
        first.element_id,
        third.element_id,
    )
    assert overlap_findings[2].element_ids == (
        second.element_id,
        third.element_id,
    )


def test_reports_out_of_bounds_and_pair_overlap_independently():
    first = make_element(name="Outside wall", x=10.5)
    second = make_element(name="Overlapping wall", x=10.75)

    report = validate_building_spatial(
        make_model(first, second),
        make_bounds(),
    )

    assert (
        len(
            findings_with_code(
                report,
                SpatialFindingCode.ELEMENT_OUT_OF_BOUNDS,
            )
        )
        == 2
    )

    assert (
        len(
            findings_with_code(
                report,
                SpatialFindingCode.POTENTIAL_ELEMENT_OVERLAP,
            )
        )
        == 1
    )

    assert report.has_errors is True
    assert report.is_valid is False


def test_validation_does_not_mutate_source_model():
    first = make_element(name="Wall A")
    second = make_element(name="Wall B", x=0.5)
    model = make_model(first, second)
    original = model.model_dump()

    validate_building_spatial(model, make_bounds(), tolerance=0.01)

    assert model.model_dump() == original


def test_rejects_wrong_model_type():
    with pytest.raises(TypeError, match="BuildingModel3D"):
        validate_building_spatial(object(), make_bounds())


def test_rejects_wrong_building_bounds_type():
    with pytest.raises(TypeError, match="BuildingSpatialBounds"):
        validate_building_spatial(make_model(make_element()), object())


@pytest.mark.parametrize(
    "tolerance",
    [
        True,
        False,
        -0.1,
        float("nan"),
        float("inf"),
        float("-inf"),
        1_000_001,
        10**1000,
        "0.1",
        None,
    ],
)
def test_rejects_invalid_tolerance(tolerance):
    with pytest.raises((ValueError, TypeError)):
        validate_building_spatial(
            make_model(make_element()),
            make_bounds(),
            tolerance=tolerance,
        )


def test_accepts_zero_tolerance():
    report = validate_building_spatial(
        make_model(make_element()),
        make_bounds(),
        tolerance=0,
    )

    assert report.tolerance == 0


def test_accepts_maximum_supported_tolerance():
    from buildsight.digital_twin.building_spatial_validation import (
        MAX_SPATIAL_TOLERANCE,
    )

    report = validate_building_spatial(
        make_model(make_element()),
        make_bounds(),
        tolerance=MAX_SPATIAL_TOLERANCE,
    )

    assert report.tolerance == MAX_SPATIAL_TOLERANCE


@pytest.mark.parametrize(
    ("minimum", "maximum"),
    [
        ((0, 0, 0), (0, 1, 1)),
        ((0, 0, 0), (1, 0, 1)),
        ((0, 0, 0), (1, 1, 0)),
        ((1, 0, 0), (0, 1, 1)),
        ((0, 1, 0), (1, 0, 1)),
        ((0, 0, 1), (1, 1, 0)),
    ],
)
def test_building_bounds_require_strictly_ordered_axes(minimum, maximum):
    with pytest.raises(ValidationError):
        make_bounds(minimum=minimum, maximum=maximum)


def test_element_bounding_box_allows_zero_extent_axis():
    element = ElementBoundingBox3D(
        element_id=uuid4(),
        element_name="Planar element",
        minimum=Point3D(x=0, y=0, z=0),
        maximum=Point3D(x=1, y=1, z=0),
    )

    assert element.minimum.z == element.maximum.z


def test_element_bounding_box_rejects_reversed_extents():
    with pytest.raises(ValidationError):
        ElementBoundingBox3D(
            element_id=uuid4(),
            element_name="Invalid element",
            minimum=Point3D(x=2, y=0, z=0),
            maximum=Point3D(x=1, y=1, z=1),
        )


def test_finding_requires_one_or_two_element_ids():
    with pytest.raises(ValidationError):
        SpatialValidationFinding(
            code=SpatialFindingCode.ELEMENT_OUT_OF_BOUNDS,
            severity=SpatialFindingSeverity.ERROR,
            message="Invalid finding",
            element_ids=(),
        )

    with pytest.raises(ValidationError):
        SpatialValidationFinding(
            code=SpatialFindingCode.POTENTIAL_ELEMENT_OVERLAP,
            severity=SpatialFindingSeverity.WARNING,
            message="Invalid finding",
            element_ids=(uuid4(), uuid4(), uuid4()),
        )


def test_report_rejects_duplicate_extent_element_ids():
    element_id = uuid4()

    extent = ElementBoundingBox3D(
        element_id=element_id,
        element_name="Wall",
        minimum=Point3D(x=0, y=0, z=0),
        maximum=Point3D(x=1, y=1, z=1),
    )

    with pytest.raises(ValidationError, match="unique"):
        BuildingSpatialValidationReport(
            model_id=uuid4(),
            unit=Geometry3DUnit.MILLIMETRES,
            building_bounds=make_bounds(),
            tolerance=0,
            element_bounds=(extent, extent),
            findings=(),
        )


def test_report_is_immutable():
    report = validate_building_spatial(
        make_model(make_element()),
        make_bounds(),
    )

    with pytest.raises(ValidationError):
        report.tolerance = 5


def test_report_json_round_trip():
    report = validate_building_spatial(
        make_model(
            make_element(name="Wall A"),
            make_element(name="Wall B", x=0.5),
        ),
        make_bounds(),
        tolerance=0.01,
    )

    restored = BuildingSpatialValidationReport.model_validate_json(report.model_dump_json())

    assert restored == report


def test_report_validity_ignores_warnings_and_informational_findings():
    first = make_element(name="Wall A")
    second = make_element(name="Wall B", x=0.5)

    report = validate_building_spatial(
        make_model(first, second),
        make_bounds(),
    )

    assert report.has_errors is False
    assert report.is_valid is True
    assert any(finding.severity == SpatialFindingSeverity.WARNING for finding in report.findings)


def test_spatial_validation_public_package_exports():
    from buildsight.digital_twin import (
        BuildingSpatialBounds as PublicBuildingSpatialBounds,
    )
    from buildsight.digital_twin import (
        BuildingSpatialValidationReport as PublicBuildingSpatialValidationReport,
    )
    from buildsight.digital_twin import (
        ElementBoundingBox3D as PublicElementBoundingBox3D,
    )
    from buildsight.digital_twin import (
        SpatialFindingCode as PublicSpatialFindingCode,
    )
    from buildsight.digital_twin import (
        SpatialFindingSeverity as PublicSpatialFindingSeverity,
    )
    from buildsight.digital_twin import (
        SpatialValidationFinding as PublicSpatialValidationFinding,
    )
    from buildsight.digital_twin import (
        validate_building_spatial as public_validate_building_spatial,
    )
    from buildsight.digital_twin.building_spatial_validation import (
        BuildingSpatialBounds,
        BuildingSpatialValidationReport,
        ElementBoundingBox3D,
        SpatialFindingCode,
        SpatialFindingSeverity,
        SpatialValidationFinding,
        validate_building_spatial,
    )

    assert PublicBuildingSpatialBounds is BuildingSpatialBounds
    assert PublicBuildingSpatialValidationReport is BuildingSpatialValidationReport
    assert PublicElementBoundingBox3D is ElementBoundingBox3D
    assert PublicSpatialFindingCode is SpatialFindingCode
    assert PublicSpatialFindingSeverity is SpatialFindingSeverity
    assert PublicSpatialValidationFinding is SpatialValidationFinding
    assert public_validate_building_spatial is validate_building_spatial


def test_shallow_positive_overlap_within_tolerance_is_informational():
    first = make_element(name="Element A")
    second = make_element(name="Element B", x=0.95)

    report = validate_building_spatial(
        make_model(first, second),
        make_bounds(),
        tolerance=0.1,
    )

    assert (
        findings_with_code(
            report,
            SpatialFindingCode.POTENTIAL_ELEMENT_OVERLAP,
        )
        == ()
    )

    contacts = findings_with_code(
        report,
        SpatialFindingCode.ELEMENT_BOUNDARY_CONTACT,
    )

    assert len(contacts) == 1
    assert contacts[0].severity == SpatialFindingSeverity.INFO
    assert contacts[0].element_ids == (first.element_id, second.element_id)
    assert "overlap by no more than" in contacts[0].message
