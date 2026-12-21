from uuid import uuid4

import pytest
from pydantic import ValidationError

from buildsight.digital_twin.branching import fork_digital_twin_snapshot
from buildsight.digital_twin.building_spatial_validation import (
    BuildingSpatialBounds,
    validate_building_spatial,
)
from buildsight.digital_twin.snapshot import create_digital_twin_snapshot
from buildsight.digital_twin.version_history import (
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
        name="Branching Building",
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


@pytest.fixture
def history_with_child(model, spatial_report):
    root = make_snapshot(model, spatial_report, 1)
    child = make_snapshot(model, spatial_report, 2)

    history = create_digital_twin_version_history(
        (
            make_entry(root),
            make_entry(child, root.snapshot_id),
        )
    )

    return history, root, child


def test_forks_root_into_new_branch_without_mutating_original(history_with_child):
    history, root, existing_child = history_with_child

    forked_history = fork_digital_twin_snapshot(
        history,
        root.snapshot_id,
        version=3,
    )

    assert isinstance(forked_history, DigitalTwinVersionHistory)
    assert len(history.entries) == 2
    assert len(forked_history.entries) == 3
    assert forked_history.entries[:2] == history.entries

    forked_entry = forked_history.entries[2]
    assert forked_entry.parent_snapshot_id == root.snapshot_id
    assert forked_entry.snapshot.snapshot_id != root.snapshot_id
    assert forked_entry.snapshot.snapshot_id != existing_child.snapshot_id
    assert forked_entry.snapshot.version == 3


def test_fork_preserves_source_model_and_reports(history_with_child):
    history, root, _ = history_with_child

    forked_history = fork_digital_twin_snapshot(
        history,
        root.snapshot_id,
        version=3,
    )
    forked_snapshot = forked_history.entries[-1].snapshot

    assert forked_snapshot.building_model == root.building_model
    assert forked_snapshot.building_model.model_id == root.building_model.model_id
    assert forked_snapshot.spatial_validation_report == root.spatial_validation_report
    assert forked_snapshot.estimation_report == root.estimation_report


def test_forks_from_non_root_snapshot(history_with_child):
    history, _, child = history_with_child

    forked_history = fork_digital_twin_snapshot(
        history,
        child.snapshot_id,
        version=3,
    )

    forked_entry = forked_history.entries[-1]
    assert forked_entry.parent_snapshot_id == child.snapshot_id
    assert forked_entry.snapshot.version == 3


def test_fork_preserves_existing_history_order(history_with_child):
    history, root, _ = history_with_child

    forked_history = fork_digital_twin_snapshot(
        history,
        root.snapshot_id,
        version=3,
    )

    assert forked_history.entries[0] == history.entries[0]
    assert forked_history.entries[1] == history.entries[1]


def test_forked_history_can_be_navigated_as_two_branches(history_with_child):
    history, root, existing_child = history_with_child

    forked_history = fork_digital_twin_snapshot(
        history,
        root.snapshot_id,
        version=3,
    )

    root_children = [
        entry.snapshot
        for entry in forked_history.entries
        if entry.parent_snapshot_id == root.snapshot_id
    ]

    assert {snapshot.snapshot_id for snapshot in root_children} == {
        existing_child.snapshot_id,
        forked_history.entries[-1].snapshot.snapshot_id,
    }


def test_fork_does_not_modify_source_snapshot(history_with_child):
    history, root, _ = history_with_child
    original_snapshot = root.model_dump()

    fork_digital_twin_snapshot(history, root.snapshot_id, version=3)

    assert root.model_dump() == original_snapshot


def test_fork_rejects_invalid_history_type():
    with pytest.raises(TypeError, match="DigitalTwinVersionHistory"):
        fork_digital_twin_snapshot(object(), uuid4(), version=1)


@pytest.mark.parametrize("snapshot_id", ["invalid", 123, None])
def test_fork_rejects_invalid_snapshot_id_type(history_with_child, snapshot_id):
    history, _, _ = history_with_child

    with pytest.raises(TypeError, match="UUID"):
        fork_digital_twin_snapshot(history, snapshot_id, version=3)


def test_fork_rejects_unknown_snapshot_id(history_with_child):
    history, _, _ = history_with_child

    with pytest.raises(KeyError, match="not found"):
        fork_digital_twin_snapshot(history, uuid4(), version=3)


@pytest.mark.parametrize("version", [True, False, 3.5, "3", None])
def test_fork_rejects_non_integer_version(history_with_child, version):
    history, root, _ = history_with_child

    with pytest.raises(TypeError, match="integer"):
        fork_digital_twin_snapshot(history, root.snapshot_id, version=version)


@pytest.mark.parametrize("version", [0, -1, 1, 2, 1_000_000_001])
def test_fork_rejects_version_outside_valid_range(history_with_child, version):
    history, root, _ = history_with_child

    with pytest.raises(ValueError, match="greater than the highest existing version"):
        fork_digital_twin_snapshot(history, root.snapshot_id, version=version)


def test_forked_snapshot_is_immutable(history_with_child):
    history, root, _ = history_with_child

    forked_history = fork_digital_twin_snapshot(
        history,
        root.snapshot_id,
        version=3,
    )
    forked_snapshot = forked_history.entries[-1].snapshot

    with pytest.raises(ValidationError):
        forked_snapshot.version = 4


def test_forked_history_is_immutable(history_with_child):
    history, root, _ = history_with_child

    forked_history = fork_digital_twin_snapshot(
        history,
        root.snapshot_id,
        version=3,
    )

    with pytest.raises(ValidationError):
        forked_history.entries = history.entries


def test_forked_history_rejects_invalid_extra_data(history_with_child):
    history, root, _ = history_with_child

    forked_history = fork_digital_twin_snapshot(
        history,
        root.snapshot_id,
        version=3,
    )

    with pytest.raises(ValidationError):
        forked_history.entries[-1].unexpected = True
