from uuid import uuid4

import pytest
from pydantic import ValidationError

from buildsight.digital_twin.branch_analysis import (
    DigitalTwinBranchDivergenceReport,
    analyze_digital_twin_branch_divergence,
    find_common_ancestor,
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
        name="Branch Analysis Building",
        unit=Geometry3DUnit.MILLIMETRES,
        elements=(element,),
    )


def make_snapshot(model, version):
    bounds = BuildingSpatialBounds(
        minimum=Point3D(x=-1, y=-1, z=-1),
        maximum=Point3D(x=4, y=4, z=4),
    )
    report = validate_building_spatial(model, bounds)
    return create_digital_twin_snapshot(
        model,
        report,
        version=version,
    )


def make_history(root_model, first_model, second_model):
    root = make_snapshot(root_model, 1)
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


def test_find_common_ancestor_returns_shared_root(model):
    changed = model.elements[0].model_copy(update={"material": "Steel"})
    changed_model = model.model_copy(update={"elements": (changed,)})

    history, root, first, second = make_history(
        model,
        changed_model,
        model,
    )

    result = find_common_ancestor(
        history,
        first.snapshot_id,
        second.snapshot_id,
    )

    assert result.snapshot_id == root.snapshot_id


def test_find_common_ancestor_returns_nearest_shared_snapshot(model):
    root = make_snapshot(model, 1)

    branch_model = model.model_copy(update={"name": "Intermediate Building"})
    shared = make_snapshot(branch_model, 2)

    first_model = branch_model.model_copy(update={"name": "First Branch"})
    second_model = branch_model.model_copy(update={"name": "Second Branch"})

    first = make_snapshot(first_model, 3)
    second = make_snapshot(second_model, 4)

    from buildsight.digital_twin.version_history import (
        DigitalTwinSnapshotHistoryEntry,
    )

    history = create_digital_twin_version_history(
        (
            DigitalTwinSnapshotHistoryEntry(snapshot=root),
            DigitalTwinSnapshotHistoryEntry(
                snapshot=shared,
                parent_snapshot_id=root.snapshot_id,
            ),
            DigitalTwinSnapshotHistoryEntry(
                snapshot=first,
                parent_snapshot_id=shared.snapshot_id,
            ),
            DigitalTwinSnapshotHistoryEntry(
                snapshot=second,
                parent_snapshot_id=shared.snapshot_id,
            ),
        )
    )

    result = find_common_ancestor(
        history,
        first.snapshot_id,
        second.snapshot_id,
    )

    assert result.snapshot_id == shared.snapshot_id


def test_detects_first_branch_only_element_change(model):
    changed = model.elements[0].model_copy(update={"material": "Steel"})
    changed_model = model.model_copy(update={"elements": (changed,)})

    history, root, first, second = make_history(
        model,
        changed_model,
        model,
    )

    report = analyze_digital_twin_branch_divergence(
        history,
        first.snapshot_id,
        second.snapshot_id,
    )

    assert report.common_ancestor_snapshot_id == root.snapshot_id
    assert report.first_branch_only_element_ids == (model.elements[0].element_id,)
    assert report.second_branch_only_element_ids == ()
    assert report.convergent_element_ids == ()
    assert report.conflicting_element_ids == ()


def test_detects_second_branch_only_element_change(model):
    changed = model.elements[0].model_copy(update={"material": "Steel"})
    changed_model = model.model_copy(update={"elements": (changed,)})

    history, root, first, second = make_history(
        model,
        model,
        changed_model,
    )

    report = analyze_digital_twin_branch_divergence(
        history,
        first.snapshot_id,
        second.snapshot_id,
    )

    assert report.common_ancestor_snapshot_id == root.snapshot_id
    assert report.first_branch_only_element_ids == ()
    assert report.second_branch_only_element_ids == (model.elements[0].element_id,)


def test_detects_convergent_changes(model):
    changed = model.elements[0].model_copy(update={"material": "Steel"})
    changed_model = model.model_copy(update={"elements": (changed,)})

    history, _, first, second = make_history(
        model,
        changed_model,
        changed_model,
    )

    report = analyze_digital_twin_branch_divergence(
        history,
        first.snapshot_id,
        second.snapshot_id,
    )

    assert report.convergent_element_ids == (model.elements[0].element_id,)
    assert report.conflicting_element_ids == ()


def test_detects_conflicting_changes(model):
    first_element = model.elements[0].model_copy(update={"material": "Steel"})
    second_element = model.elements[0].model_copy(update={"material": "Timber"})

    first_model = model.model_copy(update={"elements": (first_element,)})
    second_model = model.model_copy(update={"elements": (second_element,)})

    history, _, first, second = make_history(
        model,
        first_model,
        second_model,
    )

    report = analyze_digital_twin_branch_divergence(
        history,
        first.snapshot_id,
        second.snapshot_id,
    )

    assert report.conflicting_element_ids == (model.elements[0].element_id,)
    assert report.convergent_element_ids == ()


def test_detects_element_added_on_one_branch(model):
    added = model.elements[0].model_copy(
        update={
            "element_id": uuid4(),
            "name": "Interior wall",
        }
    )
    expanded_model = model.model_copy(update={"elements": model.elements + (added,)})

    history, _, first, second = make_history(
        model,
        expanded_model,
        model,
    )

    report = analyze_digital_twin_branch_divergence(
        history,
        first.snapshot_id,
        second.snapshot_id,
    )

    assert added.element_id in report.first_branch_only_element_ids


def test_ancestor_comparison_has_no_empty_branch_comparison(model):
    changed = model.elements[0].model_copy(update={"material": "Steel"})
    changed_model = model.model_copy(update={"elements": (changed,)})

    history, root, child, _ = make_history(
        model,
        changed_model,
        model,
    )

    report = analyze_digital_twin_branch_divergence(
        history,
        root.snapshot_id,
        child.snapshot_id,
    )

    assert report.first_snapshot_id == root.snapshot_id
    assert report.first_branch_comparison is None
    assert report.second_branch_comparison is not None
    assert report.second_branch_only_element_ids == (model.elements[0].element_id,)


def test_rejects_same_snapshot_ids(model):
    history, root, _, _ = make_history(model, model, model)

    with pytest.raises(ValueError, match="different IDs"):
        analyze_digital_twin_branch_divergence(
            history,
            root.snapshot_id,
            root.snapshot_id,
        )


def test_rejects_unknown_snapshot_id(model):
    history, _, first, _ = make_history(model, model, model)

    with pytest.raises(KeyError, match="not found"):
        find_common_ancestor(
            history,
            first.snapshot_id,
            uuid4(),
        )


@pytest.mark.parametrize(
    "first_id,second_id",
    [
        ("not-a-uuid", uuid4()),
        (uuid4(), "not-a-uuid"),
    ],
)
def test_rejects_invalid_snapshot_id_types(
    model,
    first_id,
    second_id,
):
    history, _, _, _ = make_history(model, model, model)

    with pytest.raises(TypeError, match="UUID"):
        find_common_ancestor(history, first_id, second_id)


def test_rejects_invalid_history_type():
    with pytest.raises(TypeError, match="DigitalTwinVersionHistory"):
        find_common_ancestor(None, uuid4(), uuid4())


def test_divergence_report_is_immutable(model):
    changed = model.elements[0].model_copy(update={"material": "Steel"})
    changed_model = model.model_copy(update={"elements": (changed,)})

    history, _, first, second = make_history(
        model,
        changed_model,
        model,
    )

    report = analyze_digital_twin_branch_divergence(
        history,
        first.snapshot_id,
        second.snapshot_id,
    )

    with pytest.raises(ValidationError):
        report.first_version = 999


def test_divergence_report_rejects_duplicate_classifications(model):
    changed = model.elements[0].model_copy(update={"material": "Steel"})
    changed_model = model.model_copy(update={"elements": (changed,)})

    history, _, first, second = make_history(
        model,
        changed_model,
        model,
    )

    report = analyze_digital_twin_branch_divergence(
        history,
        first.snapshot_id,
        second.snapshot_id,
    )

    data = report.model_dump()
    element_id = model.elements[0].element_id
    data["second_branch_only_element_ids"] = (element_id,)

    with pytest.raises(ValidationError, match="unique and disjoint"):
        DigitalTwinBranchDivergenceReport(**data)


def test_divergence_report_rejects_unsorted_classifications(model):
    changed_model = model.model_copy(update={"name": "Changed"})
    history, _, first, second = make_history(
        model,
        changed_model,
        model,
    )

    report = analyze_digital_twin_branch_divergence(
        history,
        first.snapshot_id,
        second.snapshot_id,
    )

    ids = (uuid4(), uuid4())
    data = report.model_dump()
    data["first_branch_only_element_ids"] = tuple(sorted(ids, key=str, reverse=True))

    with pytest.raises(ValidationError, match="must be sorted"):
        DigitalTwinBranchDivergenceReport(**data)


def test_detects_element_removed_on_one_branch(model):
    removed = model.elements[0]
    retained = removed.model_copy(
        update={
            "element_id": uuid4(),
            "name": "Retained wall",
        }
    )

    root_model = model.model_copy(update={"elements": (removed, retained)})
    reduced_model = model.model_copy(update={"elements": (retained,)})

    history, _, first, second = make_history(
        root_model,
        reduced_model,
        root_model,
    )

    report = analyze_digital_twin_branch_divergence(
        history,
        first.snapshot_id,
        second.snapshot_id,
    )

    assert report.first_branch_only_element_ids == (removed.element_id,)
    assert report.second_branch_only_element_ids == ()
    assert report.convergent_element_ids == ()
    assert report.conflicting_element_ids == ()


def test_detects_element_removed_on_both_branches(model):
    removed = model.elements[0]
    retained = removed.model_copy(
        update={
            "element_id": uuid4(),
            "name": "Retained wall",
        }
    )

    root_model = model.model_copy(update={"elements": (removed, retained)})
    reduced_model = model.model_copy(update={"elements": (retained,)})

    history, _, first, second = make_history(
        root_model,
        reduced_model,
        reduced_model,
    )

    report = analyze_digital_twin_branch_divergence(
        history,
        first.snapshot_id,
        second.snapshot_id,
    )

    assert report.convergent_element_ids == (removed.element_id,)
    assert report.first_branch_only_element_ids == ()
    assert report.second_branch_only_element_ids == ()
    assert report.conflicting_element_ids == ()


def test_divergence_report_rejects_incorrect_classification(model):
    changed = model.elements[0].model_copy(update={"material": "Steel"})
    changed_model = model.model_copy(update={"elements": (changed,)})

    history, _, first, second = make_history(
        model,
        changed_model,
        model,
    )

    report = analyze_digital_twin_branch_divergence(
        history,
        first.snapshot_id,
        second.snapshot_id,
    )

    data = report.model_dump()
    data["first_branch_only_element_ids"] = ()
    data["second_branch_only_element_ids"] = (model.elements[0].element_id,)

    with pytest.raises(ValidationError):
        DigitalTwinBranchDivergenceReport(**data)
