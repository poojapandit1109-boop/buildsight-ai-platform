from uuid import uuid4

import pytest
from pydantic import ValidationError

from buildsight.digital_twin import plan_digital_twin_branch_merge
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
        name="Merge Planning Building",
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


def change_material(model, material):
    element = model.elements[0].model_copy(update={"material": material})
    return model.model_copy(update={"elements": (element,)})


def test_unchanged_branches_need_no_review(model):
    history, _, first, second = make_history(model, model, model)
    plan = plan_digital_twin_branch_merge(history, first.snapshot_id, second.snapshot_id)

    assert plan.first_branch_only_element_ids == ()
    assert plan.second_branch_only_element_ids == ()
    assert plan.convergent_element_ids == ()
    assert plan.conflicting_element_ids == ()
    assert not plan.requires_manual_review


def test_first_branch_only_change(model):
    changed = change_material(model, "Steel")
    history, _, first, second = make_history(model, changed, model)
    plan = plan_digital_twin_branch_merge(history, first.snapshot_id, second.snapshot_id)

    assert plan.first_branch_only_element_ids == (model.elements[0].element_id,)
    assert not plan.has_element_conflicts
    assert not plan.requires_manual_review


def test_second_branch_only_change(model):
    changed = change_material(model, "Steel")
    history, _, first, second = make_history(model, model, changed)
    plan = plan_digital_twin_branch_merge(history, first.snapshot_id, second.snapshot_id)

    assert plan.second_branch_only_element_ids == (model.elements[0].element_id,)
    assert not plan.requires_manual_review


def test_convergent_changes_need_no_review(model):
    changed = change_material(model, "Steel")
    history, _, first, second = make_history(model, changed, changed)
    plan = plan_digital_twin_branch_merge(history, first.snapshot_id, second.snapshot_id)

    assert plan.convergent_element_ids == (model.elements[0].element_id,)
    assert not plan.has_element_conflicts
    assert not plan.requires_manual_review


def test_conflicting_changes_require_review(model):
    first_model = change_material(model, "Steel")
    second_model = change_material(model, "Timber")
    history, _, first, second = make_history(model, first_model, second_model)
    plan = plan_digital_twin_branch_merge(history, first.snapshot_id, second.snapshot_id)

    assert plan.conflicting_element_ids == (model.elements[0].element_id,)
    assert plan.has_element_conflicts
    assert plan.requires_manual_review


def test_independent_element_changes(model):
    first_element = model.elements[0]
    second_element = first_element.model_copy(
        update={"element_id": uuid4(), "name": "Interior wall"}
    )
    root_model = model.model_copy(update={"elements": (first_element, second_element)})
    first_model = root_model.model_copy(
        update={
            "elements": (
                first_element.model_copy(update={"material": "Steel"}),
                second_element,
            )
        }
    )
    second_model = root_model.model_copy(
        update={
            "elements": (
                first_element,
                second_element.model_copy(update={"material": "Timber"}),
            )
        }
    )
    history, _, first, second = make_history(root_model, first_model, second_model)
    plan = plan_digital_twin_branch_merge(history, first.snapshot_id, second.snapshot_id)

    assert plan.first_branch_only_element_ids == (first_element.element_id,)
    assert plan.second_branch_only_element_ids == (second_element.element_id,)
    assert not plan.requires_manual_review


def test_metadata_change_requires_review(model):
    changed = model.model_copy(update={"name": "Renamed Building"})
    history, _, first, second = make_history(model, changed, model)
    plan = plan_digital_twin_branch_merge(history, first.snapshot_id, second.snapshot_id)

    assert plan.requires_non_element_review
    assert plan.requires_manual_review
    assert not plan.has_element_conflicts


def test_planning_does_not_modify_history(model):
    changed = change_material(model, "Steel")
    history, _, first, second = make_history(model, changed, model)
    before = history.model_dump_json()

    plan_digital_twin_branch_merge(history, first.snapshot_id, second.snapshot_id)

    assert history.model_dump_json() == before


def test_merge_plan_is_immutable(model):
    history, _, first, second = make_history(model, model, model)
    plan = plan_digital_twin_branch_merge(history, first.snapshot_id, second.snapshot_id)

    with pytest.raises(ValidationError):
        plan.divergence = plan.divergence


def test_rejects_identical_snapshot_ids(model):
    history, _, first, _ = make_history(model, model, model)

    with pytest.raises(ValueError, match="different IDs"):
        plan_digital_twin_branch_merge(history, first.snapshot_id, first.snapshot_id)


def test_rejects_unknown_snapshot_id(model):
    history, _, first, _ = make_history(model, model, model)

    with pytest.raises(KeyError):
        plan_digital_twin_branch_merge(history, first.snapshot_id, uuid4())


def test_rejects_invalid_snapshot_id_type(model):
    history, _, first, _ = make_history(model, model, model)

    with pytest.raises(TypeError, match="UUID"):
        plan_digital_twin_branch_merge(history, first.snapshot_id, "invalid-id")


def test_rejects_invalid_history_type():
    with pytest.raises(TypeError, match="DigitalTwinVersionHistory"):
        plan_digital_twin_branch_merge(None, uuid4(), uuid4())


def test_ancestor_and_child_comparison(model):
    changed = change_material(model, "Steel")
    history, root, child, _ = make_history(model, changed, model)
    plan = plan_digital_twin_branch_merge(history, root.snapshot_id, child.snapshot_id)

    assert plan.first_branch_only_element_ids == ()
    assert plan.second_branch_only_element_ids == (model.elements[0].element_id,)
    assert not plan.requires_manual_review
