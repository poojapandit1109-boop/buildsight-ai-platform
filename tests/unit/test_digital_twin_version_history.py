"""Tests for immutable digital twin version history and lineage."""

from uuid import uuid4

import pytest
from pydantic import ValidationError

from buildsight.digital_twin.building_spatial_validation import (
    BuildingSpatialBounds,
    validate_building_spatial,
)
from buildsight.digital_twin.snapshot import create_digital_twin_snapshot
from buildsight.digital_twin.version_history import (
    DigitalTwinMergeProvenance,
    DigitalTwinSnapshotHistoryEntry,
    DigitalTwinVersionHistory,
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
        mesh=Mesh3D(vertices=vertices, faces=faces),
    )
    return BuildingModel3D(
        name="Version History Building",
        unit=Geometry3DUnit.MILLIMETRES,
        elements=(element,),
    )


@pytest.fixture
def spatial_report(model):
    bounds = BuildingSpatialBounds(
        minimum=Point3D(x=-1, y=-1, z=-1),
        maximum=Point3D(x=2, y=2, z=2),
    )
    return validate_building_spatial(model, bounds)


def make_snapshot(model, spatial_report, version):
    return create_digital_twin_snapshot(
        model,
        spatial_report,
        version=version,
    )


def make_entry(snapshot, parent=None):
    return DigitalTwinSnapshotHistoryEntry(
        snapshot=snapshot,
        parent_snapshot_id=parent,
    )


def test_creates_single_snapshot_root_history(model, spatial_report):
    snapshot = make_snapshot(model, spatial_report, 1)

    history = create_digital_twin_version_history((make_entry(snapshot),))

    assert isinstance(history, DigitalTwinVersionHistory)
    assert history.model_id == model.model_id
    assert len(history.entries) == 1
    assert history.entries[0].snapshot == snapshot
    assert history.entries[0].parent_snapshot_id is None


def test_accepts_linear_snapshot_lineage(model, spatial_report):
    first = make_snapshot(model, spatial_report, 1)
    second = make_snapshot(model, spatial_report, 2)
    third = make_snapshot(model, spatial_report, 3)

    history = create_digital_twin_version_history(
        (
            make_entry(first),
            make_entry(second, first.snapshot_id),
            make_entry(third, second.snapshot_id),
        )
    )

    assert len(history.entries) == 3
    assert history.entries[2].parent_snapshot_id == second.snapshot_id


def test_accepts_branching_snapshot_lineage(model, spatial_report):
    root = make_snapshot(model, spatial_report, 1)
    branch_a = make_snapshot(model, spatial_report, 2)
    branch_b = make_snapshot(model, spatial_report, 3)

    history = create_digital_twin_version_history(
        (
            make_entry(root),
            make_entry(branch_a, root.snapshot_id),
            make_entry(branch_b, root.snapshot_id),
        )
    )

    assert len(history.entries) == 3
    assert history.entries[1].parent_snapshot_id == root.snapshot_id
    assert history.entries[2].parent_snapshot_id == root.snapshot_id


def test_history_is_independent_of_entry_order(model, spatial_report):
    root = make_snapshot(model, spatial_report, 1)
    child = make_snapshot(model, spatial_report, 2)

    history = create_digital_twin_version_history(
        (
            make_entry(child, root.snapshot_id),
            make_entry(root),
        )
    )

    assert history.entries[0].snapshot.snapshot_id == child.snapshot_id


def test_rejects_empty_history():
    with pytest.raises(ValueError, match="at least one"):
        create_digital_twin_version_history(())


@pytest.mark.parametrize("entries", [{}, "invalid", 123])
def test_factory_rejects_invalid_entries_container(entries):
    with pytest.raises(TypeError, match="tuple or list"):
        create_digital_twin_version_history(entries)


def test_factory_rejects_invalid_entry_type():
    snapshot_like = object()

    with pytest.raises(TypeError, match="DigitalTwinSnapshotHistoryEntry"):
        create_digital_twin_version_history((snapshot_like,))


def test_rejects_multiple_root_snapshots(model, spatial_report):
    first = make_snapshot(model, spatial_report, 1)
    second = make_snapshot(model, spatial_report, 2)

    with pytest.raises(ValidationError, match="exactly one root"):
        create_digital_twin_version_history((make_entry(first), make_entry(second)))


def test_rejects_missing_parent_snapshot(model, spatial_report):
    root = make_snapshot(model, spatial_report, 1)
    child = make_snapshot(model, spatial_report, 2)

    with pytest.raises(ValidationError, match="must exist"):
        create_digital_twin_version_history(
            (
                make_entry(root),
                make_entry(child, uuid4()),
            )
        )


def test_rejects_parent_with_same_or_higher_version(model, spatial_report):
    parent = make_snapshot(model, spatial_report, 3)
    child = make_snapshot(model, spatial_report, 2)

    with pytest.raises(ValidationError, match="precede"):
        create_digital_twin_version_history(
            (
                make_entry(parent),
                make_entry(child, parent.snapshot_id),
            )
        )


def test_rejects_duplicate_snapshot_ids(model, spatial_report):
    snapshot = make_snapshot(model, spatial_report, 1)

    duplicate = snapshot.model_copy(update={"version": 2})

    with pytest.raises(ValidationError, match="Snapshot IDs"):
        create_digital_twin_version_history(
            (
                make_entry(snapshot),
                make_entry(duplicate),
            )
        )


def test_rejects_duplicate_version_numbers(model, spatial_report):
    first = make_snapshot(model, spatial_report, 1)
    second = make_snapshot(model, spatial_report, 1)

    with pytest.raises(ValidationError, match="versions must be unique"):
        create_digital_twin_version_history(
            (make_entry(first), make_entry(second, first.snapshot_id))
        )


def test_rejects_snapshot_from_different_building_model(model, spatial_report):
    root = make_snapshot(model, spatial_report, 1)

    other_model = model.model_copy(update={"model_id": uuid4()})
    other_report = spatial_report.model_copy(update={"model_id": other_model.model_id})
    other_snapshot = make_snapshot(other_model, other_report, 2)

    with pytest.raises(ValidationError, match="history model_id"):
        create_digital_twin_version_history(
            (
                make_entry(root),
                make_entry(other_snapshot, root.snapshot_id),
            )
        )


def test_rejects_snapshot_as_its_own_parent(model, spatial_report):
    snapshot = make_snapshot(model, spatial_report, 1)

    with pytest.raises(ValidationError, match="own parent"):
        make_entry(snapshot, snapshot.snapshot_id)


def test_history_is_immutable(model, spatial_report):
    snapshot = make_snapshot(model, spatial_report, 1)
    history = create_digital_twin_version_history((make_entry(snapshot),))

    with pytest.raises(ValidationError):
        history.model_id = uuid4()

    with pytest.raises(ValidationError):
        history.entries[0].parent_snapshot_id = uuid4()


def test_history_rejects_extra_fields(model, spatial_report):
    snapshot = make_snapshot(model, spatial_report, 1)

    with pytest.raises(ValidationError, match="Extra inputs"):
        DigitalTwinSnapshotHistoryEntry(
            snapshot=snapshot,
            unexpected=True,
        )


def test_history_json_round_trip(model, spatial_report):
    root = make_snapshot(model, spatial_report, 1)
    child = make_snapshot(model, spatial_report, 2)
    history = create_digital_twin_version_history(
        (
            make_entry(root),
            make_entry(child, root.snapshot_id),
        )
    )

    restored = DigitalTwinVersionHistory.model_validate_json(history.model_dump_json())

    assert restored == history
    assert restored.model_id == model.model_id
    assert restored.entries[1].parent_snapshot_id == root.snapshot_id


def make_provenance_history(model, spatial_report):
    root = make_snapshot(model, spatial_report, 1)
    first = make_snapshot(model, spatial_report, 2)
    second = make_snapshot(model, spatial_report, 3)
    result = make_snapshot(model, spatial_report, 4)

    record = DigitalTwinMergeProvenance(
        common_ancestor_snapshot_id=root.snapshot_id,
        common_ancestor_version=1,
        first_source_snapshot_id=first.snapshot_id,
        first_source_version=2,
        second_source_snapshot_id=second.snapshot_id,
        second_source_version=3,
        resulting_snapshot_id=result.snapshot_id,
        resulting_version=4,
        accepted_second_branch_element_ids=(model.elements[0].element_id,),
    )

    entries = (
        make_entry(root),
        make_entry(first, root.snapshot_id),
        make_entry(second, root.snapshot_id),
        make_entry(result, first.snapshot_id),
    )

    return create_digital_twin_version_history(entries, (record,)), record


def test_merge_provenance_is_persisted_and_json_round_trips(model, spatial_report):
    history, record = make_provenance_history(model, spatial_report)

    restored = DigitalTwinVersionHistory.model_validate_json(history.model_dump_json())

    assert restored == history
    assert restored.merge_records == (record,)
    assert restored.merge_records[0].common_ancestor_version == 1
    assert restored.merge_records[0].first_source_version == 2
    assert restored.merge_records[0].second_source_version == 3
    assert restored.merge_records[0].resulting_version == 4
    assert restored.merge_records[0].accepted_second_branch_element_ids == (
        model.elements[0].element_id,
    )


def test_merge_provenance_is_immutable(model, spatial_report):
    _, record = make_provenance_history(model, spatial_report)

    with pytest.raises(ValidationError):
        record.resulting_version = 99

    with pytest.raises(ValidationError):
        record.accepted_second_branch_element_ids = ()


def test_history_without_merge_records_remains_backward_compatible(model, spatial_report):
    snapshot = make_snapshot(model, spatial_report, 1)

    history = create_digital_twin_version_history((make_entry(snapshot),))

    assert history.merge_records == ()


def test_rejects_merge_provenance_missing_snapshot(model, spatial_report):
    history, record = make_provenance_history(model, spatial_report)

    invalid_record = record.model_copy(update={"common_ancestor_snapshot_id": uuid4()})

    with pytest.raises(ValidationError, match="common ancestor snapshot must exist"):
        create_digital_twin_version_history(history.entries, (invalid_record,))


def test_rejects_merge_provenance_version_mismatch(model, spatial_report):
    history, record = make_provenance_history(model, spatial_report)

    invalid_record = record.model_copy(update={"first_source_version": 3})

    with pytest.raises(ValidationError, match="first source version does not match"):
        create_digital_twin_version_history(history.entries, (invalid_record,))


def test_rejects_merge_result_with_wrong_parent(model, spatial_report):
    history, record = make_provenance_history(model, spatial_report)

    result_entry = next(
        entry
        for entry in history.entries
        if entry.snapshot.snapshot_id == record.resulting_snapshot_id
    )

    invalid_entries = tuple(
        make_entry(entry.snapshot, record.second_source_snapshot_id)
        if entry.snapshot.snapshot_id == record.resulting_snapshot_id
        else entry
        for entry in history.entries
    )

    assert result_entry.parent_snapshot_id == record.first_source_snapshot_id

    with pytest.raises(ValidationError, match="first source snapshot as its parent"):
        create_digital_twin_version_history(invalid_entries, (record,))


def test_rejects_duplicate_merge_result_records(model, spatial_report):
    history, record = make_provenance_history(model, spatial_report)

    with pytest.raises(ValidationError, match="only one merge record"):
        create_digital_twin_version_history(
            history.entries,
            (record, record),
        )


def test_rejects_duplicate_accepted_element_ids(model, spatial_report):
    root = make_snapshot(model, spatial_report, 1)
    first = make_snapshot(model, spatial_report, 2)
    second = make_snapshot(model, spatial_report, 3)
    result = make_snapshot(model, spatial_report, 4)

    element_id = model.elements[0].element_id

    with pytest.raises(ValidationError, match="Accepted element IDs must be unique"):
        DigitalTwinMergeProvenance(
            common_ancestor_snapshot_id=root.snapshot_id,
            common_ancestor_version=1,
            first_source_snapshot_id=first.snapshot_id,
            first_source_version=2,
            second_source_snapshot_id=second.snapshot_id,
            second_source_version=3,
            resulting_snapshot_id=result.snapshot_id,
            resulting_version=4,
            accepted_second_branch_element_ids=(element_id, element_id),
        )


def test_rejects_common_ancestor_not_shared_by_both_sources(model, spatial_report):
    root = make_snapshot(model, spatial_report, 1)
    intermediate = make_snapshot(model, spatial_report, 2)
    first = make_snapshot(model, spatial_report, 3)
    second = make_snapshot(model, spatial_report, 4)
    result = make_snapshot(model, spatial_report, 5)

    record = DigitalTwinMergeProvenance(
        common_ancestor_snapshot_id=intermediate.snapshot_id,
        common_ancestor_version=2,
        first_source_snapshot_id=first.snapshot_id,
        first_source_version=3,
        second_source_snapshot_id=second.snapshot_id,
        second_source_version=4,
        resulting_snapshot_id=result.snapshot_id,
        resulting_version=5,
    )

    entries = (
        make_entry(root),
        make_entry(intermediate, root.snapshot_id),
        make_entry(first, intermediate.snapshot_id),
        make_entry(second, root.snapshot_id),
        make_entry(result, first.snapshot_id),
    )

    with pytest.raises(
        ValidationError,
        match="ancestor of both source snapshots",
    ):
        create_digital_twin_version_history(entries, (record,))
