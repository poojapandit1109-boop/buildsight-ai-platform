from uuid import uuid4

import pytest
from buildsight.digital_twin.navigation import (
    get_child_snapshots,
    get_latest_snapshot,
    get_latest_snapshot_on_branch,
    get_parent_snapshot,
    get_root_snapshot,
    get_snapshot,
    get_snapshot_lineage,
)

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
def history_data():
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
    model = BuildingModel3D(
        name="Navigation Test Building",
        unit=Geometry3DUnit.MILLIMETRES,
        elements=(element,),
    )
    bounds = BuildingSpatialBounds(
        minimum=Point3D(x=-1, y=-1, z=-1),
        maximum=Point3D(x=2, y=2, z=2),
    )
    spatial_report = validate_building_spatial(model, bounds)

    root = create_digital_twin_snapshot(model, spatial_report, version=1)
    branch_a = create_digital_twin_snapshot(model, spatial_report, version=2)
    branch_b = create_digital_twin_snapshot(model, spatial_report, version=3)
    leaf_a = create_digital_twin_snapshot(model, spatial_report, version=4)

    history = create_digital_twin_version_history(
        (
            DigitalTwinSnapshotHistoryEntry(
                snapshot=leaf_a,
                parent_snapshot_id=branch_a.snapshot_id,
            ),
            DigitalTwinSnapshotHistoryEntry(
                snapshot=branch_b,
                parent_snapshot_id=root.snapshot_id,
            ),
            DigitalTwinSnapshotHistoryEntry(snapshot=root),
            DigitalTwinSnapshotHistoryEntry(
                snapshot=branch_a,
                parent_snapshot_id=root.snapshot_id,
            ),
        )
    )

    return {
        "history": history,
        "root": root,
        "branch_a": branch_a,
        "branch_b": branch_b,
        "leaf_a": leaf_a,
    }


def test_get_snapshot_returns_matching_snapshot(history_data):
    data = history_data
    result = get_snapshot(data["history"], data["branch_a"].snapshot_id)
    assert result == data["branch_a"]


def test_get_snapshot_rejects_unknown_id(history_data):
    with pytest.raises(KeyError, match="not found"):
        get_snapshot(history_data["history"], uuid4())


def test_get_root_snapshot_returns_single_root(history_data):
    data = history_data
    assert get_root_snapshot(data["history"]) == data["root"]


def test_get_parent_snapshot_returns_immediate_parent(history_data):
    data = history_data
    assert get_parent_snapshot(data["history"], data["leaf_a"].snapshot_id) == data["branch_a"]


def test_root_snapshot_has_no_parent(history_data):
    data = history_data
    assert get_parent_snapshot(data["history"], data["root"].snapshot_id) is None


def test_get_child_snapshots_returns_direct_children_in_version_order(history_data):
    data = history_data
    children = get_child_snapshots(data["history"], data["root"].snapshot_id)
    assert children == (data["branch_a"], data["branch_b"])


def test_leaf_snapshot_has_no_children(history_data):
    data = history_data
    assert get_child_snapshots(data["history"], data["leaf_a"].snapshot_id) == ()


def test_get_snapshot_lineage_returns_root_to_target(history_data):
    data = history_data
    lineage = get_snapshot_lineage(data["history"], data["leaf_a"].snapshot_id)
    assert lineage == (data["root"], data["branch_a"], data["leaf_a"])


def test_root_lineage_contains_only_root(history_data):
    data = history_data
    assert get_snapshot_lineage(data["history"], data["root"].snapshot_id) == (data["root"],)


def test_get_latest_snapshot_returns_highest_version(history_data):
    data = history_data
    assert get_latest_snapshot(data["history"]) == data["leaf_a"]


def test_latest_snapshot_on_branch_returns_latest_descendant(history_data):
    data = history_data
    result = get_latest_snapshot_on_branch(
        data["history"],
        data["branch_a"].snapshot_id,
    )
    assert result == data["leaf_a"]


def test_latest_snapshot_on_branch_includes_selected_snapshot(history_data):
    data = history_data
    result = get_latest_snapshot_on_branch(
        data["history"],
        data["branch_b"].snapshot_id,
    )
    assert result == data["branch_b"]


def test_latest_snapshot_on_root_branch_returns_latest_in_tree(history_data):
    data = history_data
    result = get_latest_snapshot_on_branch(
        data["history"],
        data["root"].snapshot_id,
    )
    assert result == data["leaf_a"]


@pytest.mark.parametrize(
    "function,args",
    [
        (get_snapshot, (None, uuid4())),
        (get_root_snapshot, (None,)),
        (get_parent_snapshot, (None, uuid4())),
        (get_child_snapshots, (None, uuid4())),
        (get_snapshot_lineage, (None, uuid4())),
        (get_latest_snapshot, (None,)),
        (get_latest_snapshot_on_branch, (None, uuid4())),
    ],
)
def test_navigation_functions_reject_invalid_history_type(function, args):
    with pytest.raises(TypeError, match="DigitalTwinVersionHistory"):
        function(*args)


@pytest.mark.parametrize(
    "function",
    [
        get_snapshot,
        get_parent_snapshot,
        get_child_snapshots,
        get_snapshot_lineage,
        get_latest_snapshot_on_branch,
    ],
)
def test_navigation_functions_reject_invalid_snapshot_id_type(
    history_data,
    function,
):
    with pytest.raises(TypeError, match="UUID"):
        function(history_data["history"], "not-a-uuid")


def test_branch_lookup_rejects_unknown_snapshot(history_data):
    with pytest.raises(KeyError, match="not found"):
        get_latest_snapshot_on_branch(history_data["history"], uuid4())


def test_navigation_does_not_mutate_history(history_data):
    history = history_data["history"]
    original_entries = history.entries

    get_root_snapshot(history)
    get_latest_snapshot(history)
    get_snapshot_lineage(history, history_data["leaf_a"].snapshot_id)

    assert history.entries == original_entries
