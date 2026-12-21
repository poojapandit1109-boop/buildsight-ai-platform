"""Tests for digital twin snapshot comparison and change detection."""

from uuid import uuid4

import pytest
from pydantic import ValidationError

from buildsight.digital_twin import (
    BuildingSpatialBounds,
    DigitalTwinElementChange,
    DigitalTwinElementChangeType,
    compare_digital_twin_snapshots,
    create_digital_twin_snapshot,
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
        source_element_id=uuid4(),
        element_type=ConstructionElementType.WALL,
        name="External wall",
        level="Level 1",
        material="Concrete",
        mesh=Mesh3D(vertices=vertices, faces=faces),
    )

    return BuildingModel3D(
        name="Comparison Test Building",
        unit=Geometry3DUnit.MILLIMETRES,
        elements=(element,),
    )


@pytest.fixture
def two_element_model(model):
    second_element = model.elements[0].model_copy(
        update={
            "element_id": uuid4(),
            "name": "Interior wall",
        }
    )

    return model.model_copy(update={"elements": model.elements + (second_element,)})


def make_snapshot(model, version=1, tolerance=0.0):
    bounds = BuildingSpatialBounds(
        minimum=Point3D(x=-1, y=-1, z=-1),
        maximum=Point3D(x=4, y=4, z=4),
    )

    spatial_report = validate_building_spatial(
        model,
        bounds,
        tolerance=tolerance,
    )

    return create_digital_twin_snapshot(
        model,
        spatial_report,
        version=version,
    )


def test_detects_added_element(model, two_element_model):
    previous = make_snapshot(model, version=1)
    current = make_snapshot(two_element_model, version=2)

    report = compare_digital_twin_snapshots(previous, current)

    assert len(report.added_elements) == 1
    assert report.removed_elements == ()
    assert report.modified_elements == ()

    change = report.added_elements[0]
    assert change.change_type == DigitalTwinElementChangeType.ADDED
    assert change.previous_element is None
    assert change.current_element == two_element_model.elements[1]
    assert change.element_id == two_element_model.elements[1].element_id


def test_detects_removed_element(model, two_element_model):
    previous = make_snapshot(two_element_model, version=1)
    current = make_snapshot(model, version=2)

    report = compare_digital_twin_snapshots(previous, current)

    assert report.added_elements == ()
    assert len(report.removed_elements) == 1
    assert report.modified_elements == ()

    change = report.removed_elements[0]
    assert change.change_type == DigitalTwinElementChangeType.REMOVED
    assert change.previous_element == two_element_model.elements[1]
    assert change.current_element is None


def test_detects_modified_element(model):
    original_element = model.elements[0]
    modified_element = original_element.model_copy(update={"material": "Reinforced concrete"})

    updated_model = model.model_copy(update={"elements": (modified_element,)})

    previous = make_snapshot(model, version=1)
    current = make_snapshot(updated_model, version=2)

    report = compare_digital_twin_snapshots(previous, current)

    assert report.added_elements == ()
    assert report.removed_elements == ()
    assert len(report.modified_elements) == 1

    change = report.modified_elements[0]
    assert change.change_type == DigitalTwinElementChangeType.MODIFIED
    assert change.element_id == original_element.element_id
    assert change.previous_element == original_element
    assert change.current_element == modified_element


def test_unchanged_elements_are_not_reported_as_modified(model):
    previous = make_snapshot(model, version=1)
    current = make_snapshot(model, version=2)

    report = compare_digital_twin_snapshots(previous, current)

    assert report.added_elements == ()
    assert report.removed_elements == ()
    assert report.modified_elements == ()
    assert report.building_metadata_changed is False
    assert report.spatial_validation_changed is False
    assert report.estimation_report_changed is False


def test_element_order_does_not_create_element_changes(two_element_model):
    reordered_model = two_element_model.model_copy(
        update={"elements": tuple(reversed(two_element_model.elements))}
    )

    previous = make_snapshot(two_element_model, version=1)
    current = make_snapshot(reordered_model, version=2)

    report = compare_digital_twin_snapshots(previous, current)

    assert report.added_elements == ()
    assert report.removed_elements == ()
    assert report.modified_elements == ()


def test_detects_building_metadata_change(model):
    renamed_model = model.model_copy(update={"name": "Renamed Comparison Building"})

    previous = make_snapshot(model, version=1)
    current = make_snapshot(renamed_model, version=2)

    report = compare_digital_twin_snapshots(previous, current)

    assert report.building_metadata_changed is True
    assert report.added_elements == ()
    assert report.removed_elements == ()
    assert report.modified_elements == ()


def test_detects_spatial_validation_change(model):
    previous = make_snapshot(model, version=1, tolerance=0.0)
    current = make_snapshot(model, version=2, tolerance=0.1)

    report = compare_digital_twin_snapshots(previous, current)

    assert report.spatial_validation_changed is True
    assert report.added_elements == ()
    assert report.removed_elements == ()
    assert report.modified_elements == ()


def test_report_contains_snapshot_and_model_identity(model):
    previous = make_snapshot(model, version=3)
    current = make_snapshot(model, version=4)

    report = compare_digital_twin_snapshots(previous, current)

    assert report.model_id == model.model_id
    assert report.previous_snapshot_id == previous.snapshot_id
    assert report.current_snapshot_id == current.snapshot_id
    assert report.previous_version == 3
    assert report.current_version == 4


def test_rejects_different_building_models(model):
    previous = make_snapshot(model)

    unrelated_model = model.model_copy(update={"model_id": uuid4()})
    current = make_snapshot(unrelated_model)

    with pytest.raises(ValueError, match="same building model"):
        compare_digital_twin_snapshots(previous, current)


@pytest.mark.parametrize(
    ("previous", "current", "expected_message"),
    [
        ({}, None, "previous"),
        (None, {}, "previous"),
        (None, None, "previous"),
    ],
)
def test_rejects_invalid_snapshot_arguments(
    previous,
    current,
    expected_message,
):
    with pytest.raises(TypeError, match=expected_message):
        compare_digital_twin_snapshots(previous, current)


def test_change_record_rejects_inconsistent_added_element():
    with pytest.raises(ValidationError, match="Added elements"):
        DigitalTwinElementChange(
            element_id=uuid4(),
            change_type=DigitalTwinElementChangeType.ADDED,
        )


def test_change_record_rejects_mismatched_element_identity(model):
    element = model.elements[0]

    with pytest.raises(ValidationError, match="element IDs"):
        DigitalTwinElementChange(
            element_id=uuid4(),
            change_type=DigitalTwinElementChangeType.ADDED,
            current_element=element,
        )


def test_comparison_report_is_immutable(model):
    previous = make_snapshot(model, version=1)
    current = make_snapshot(model, version=2)

    report = compare_digital_twin_snapshots(previous, current)

    with pytest.raises(ValidationError):
        report.previous_version = 99


def test_comparison_report_json_round_trip(model, two_element_model):
    previous = make_snapshot(model, version=1)
    current = make_snapshot(two_element_model, version=2)

    report = compare_digital_twin_snapshots(previous, current)
    restored = type(report).model_validate_json(report.model_dump_json())

    assert restored == report
    assert restored.model_id == report.model_id
    assert restored.added_elements == report.added_elements


def test_comparison_does_not_mutate_source_snapshots(model, two_element_model):
    previous = make_snapshot(model, version=1)
    current = make_snapshot(two_element_model, version=2)

    original_previous_model = previous.building_model
    original_current_model = current.building_model
    original_previous_report = previous.spatial_validation_report
    original_current_report = current.spatial_validation_report

    compare_digital_twin_snapshots(previous, current)

    assert previous.building_model is original_previous_model
    assert current.building_model is original_current_model
    assert previous.spatial_validation_report is original_previous_report
    assert current.spatial_validation_report is original_current_report
    assert previous.building_model.elements == model.elements
    assert current.building_model.elements == two_element_model.elements
