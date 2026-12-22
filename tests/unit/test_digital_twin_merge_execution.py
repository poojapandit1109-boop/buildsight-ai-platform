from uuid import uuid4

import pytest
from pydantic import ValidationError

from buildsight.digital_twin import execute_digital_twin_branch_merge
from buildsight.digital_twin.building_spatial_validation import (
    BuildingSpatialBounds,
    validate_building_spatial,
)
from buildsight.digital_twin.snapshot import create_digital_twin_snapshot
from buildsight.digital_twin.version_history import (
    DigitalTwinSnapshotHistoryEntry,
    create_digital_twin_version_history,
)
from buildsight.geometry.construction_elements import ConstructionElementType
from buildsight.geometry.model_3d import (
    BuildingElement3D,
    BuildingModel3D,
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
        element_type=ConstructionElementType.WALL,
        name="External wall",
        material="Concrete",
        mesh=Mesh3D(vertices=vertices, faces=faces),
    )
    return BuildingModel3D(
        name="Merge Execution Building",
        unit=Geometry3DUnit.MILLIMETRES,
        elements=(element,),
    )


def make_snapshot(model, version):
    bounds = BuildingSpatialBounds(
        minimum=Point3D(x=-1, y=-1, z=-1),
        maximum=Point3D(x=4, y=4, z=4),
    )
    report = validate_building_spatial(model, bounds)
    return create_digital_twin_snapshot(model, report, version=version)


def make_history(model, first_model=None, second_model=None):
    first_model = first_model or model
    second_model = second_model or model

    root = make_snapshot(model, 1)
    first = make_snapshot(first_model, 2)
    second = make_snapshot(second_model, 3)

    history = create_digital_twin_version_history(
        (
            DigitalTwinSnapshotHistoryEntry(snapshot=root),
            DigitalTwinSnapshotHistoryEntry(
                snapshot=first,
                parent_snapshot_id=root.snapshot_id,
            ),
            DigitalTwinSnapshotHistoryEntry(
                snapshot=second,
                parent_snapshot_id=root.snapshot_id,
            ),
        )
    )
    return history, root, first, second


def change_material(model, material):
    element = model.elements[0].model_copy(update={"material": material})
    return model.model_copy(update={"elements": (element,)})


def test_executes_compatible_second_branch_change(model):
    changed = change_material(model, "Steel")
    history, root, first, second = make_history(model, model, changed)

    result = execute_digital_twin_branch_merge(
        history,
        first.snapshot_id,
        second.snapshot_id,
        version=4,
    )

    assert result.plan.second_branch_only_element_ids == (model.elements[0].element_id,)
    assert result.merged_snapshot.version == 4
    assert result.merged_snapshot.building_model.elements[0].material == "Steel"
    assert result.merged_snapshot.building_model.model_id == model.model_id

    assert len(result.history.merge_records) == 1

    provenance = result.history.merge_records[0]

    assert provenance.common_ancestor_snapshot_id == root.snapshot_id
    assert provenance.common_ancestor_version == root.version
    assert provenance.first_source_snapshot_id == first.snapshot_id
    assert provenance.first_source_version == first.version
    assert provenance.second_source_snapshot_id == second.snapshot_id
    assert provenance.second_source_version == second.version
    assert provenance.resulting_snapshot_id == result.merged_snapshot.snapshot_id
    assert provenance.resulting_version == result.merged_snapshot.version
    assert provenance.accepted_second_branch_element_ids == (model.elements[0].element_id,)

    merged_entry = next(
        entry
        for entry in result.history.entries
        if entry.snapshot.snapshot_id == result.merged_snapshot.snapshot_id
    )
    assert merged_entry.parent_snapshot_id == first.snapshot_id


def test_merged_snapshot_uses_first_branch_as_parent(model):
    history, _, first, second = make_history(model)

    result = execute_digital_twin_branch_merge(
        history,
        first.snapshot_id,
        second.snapshot_id,
        version=4,
    )

    merged_entry = next(
        entry
        for entry in result.history.entries
        if entry.snapshot.snapshot_id == result.merged_snapshot.snapshot_id
    )

    assert merged_entry.parent_snapshot_id == first.snapshot_id
    assert len(result.history.entries) == len(history.entries) + 1


def test_execution_does_not_modify_source_history(model):
    changed = change_material(model, "Steel")
    history, _, first, second = make_history(model, model, changed)
    original_history = history.model_dump_json()

    execute_digital_twin_branch_merge(
        history,
        first.snapshot_id,
        second.snapshot_id,
        version=4,
    )

    assert history.model_dump_json() == original_history


def test_conflicting_element_changes_are_rejected(model):
    first_model = change_material(model, "Steel")
    second_model = change_material(model, "Timber")
    history, _, first, second = make_history(
        model,
        first_model,
        second_model,
    )

    with pytest.raises(ValueError, match="manual review"):
        execute_digital_twin_branch_merge(
            history,
            first.snapshot_id,
            second.snapshot_id,
            version=4,
        )


def test_metadata_changes_are_rejected(model):
    renamed = model.model_copy(update={"name": "Renamed Building"})
    history, _, first, second = make_history(model, renamed, model)

    with pytest.raises(ValueError, match="manual review"):
        execute_digital_twin_branch_merge(
            history,
            first.snapshot_id,
            second.snapshot_id,
            version=4,
        )


@pytest.mark.parametrize(
    ("version", "exception"),
    [
        (True, TypeError),
        (4.0, TypeError),
        ("4", TypeError),
        (3, ValueError),
        (1_000_000_001, ValueError),
    ],
)
def test_rejects_invalid_merge_versions(model, version, exception):
    history, _, first, second = make_history(model)

    with pytest.raises(exception):
        execute_digital_twin_branch_merge(
            history,
            first.snapshot_id,
            second.snapshot_id,
            version=version,
        )


def test_merge_result_is_immutable(model):
    history, _, first, second = make_history(model)

    result = execute_digital_twin_branch_merge(
        history,
        first.snapshot_id,
        second.snapshot_id,
        version=4,
    )

    with pytest.raises(ValidationError):
        result.merged_snapshot = result.merged_snapshot

    with pytest.raises(ValidationError):
        result.history = history


def test_requires_manual_review_for_second_branch_addition(model):
    new_element = model.elements[0].model_copy(
        update={"element_id": uuid4(), "name": "Internal wall"}
    )
    second_model = model.model_copy(update={"elements": (*model.elements, new_element)})
    history, _, first, second = make_history(model, model, second_model)

    with pytest.raises(ValueError, match="manual review"):
        execute_digital_twin_branch_merge(
            history,
            first.snapshot_id,
            second.snapshot_id,
            version=4,
        )


def test_requires_manual_review_for_second_branch_deletion(model):
    second_model = model.model_copy(update={"elements": ()})
    history, _, first, second = make_history(model, model, second_model)

    with pytest.raises(ValueError, match="manual review"):
        execute_digital_twin_branch_merge(
            history,
            first.snapshot_id,
            second.snapshot_id,
            version=4,
        )
