from uuid import uuid4

import pytest
from pydantic import ValidationError

from buildsight.digital_twin import (
    DigitalTwinRecoveryPlan,
    plan_digital_twin_merge_recovery,
)
from buildsight.digital_twin.building_spatial_validation import (
    BuildingSpatialBounds,
    validate_building_spatial,
)
from buildsight.digital_twin.merge_execution import (
    execute_digital_twin_branch_merge,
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
def merged_data():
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

    model = BuildingModel3D(
        name="Recovery Planning Building",
        unit=Geometry3DUnit.MILLIMETRES,
        elements=(element,),
    )

    bounds = BuildingSpatialBounds(
        minimum=Point3D(x=-1, y=-1, z=-1),
        maximum=Point3D(x=4, y=4, z=4),
    )

    def make_snapshot(building_model, version):
        report = validate_building_spatial(building_model, bounds)
        return create_digital_twin_snapshot(
            building_model,
            report,
            version=version,
        )

    root = make_snapshot(model, 1)
    first = make_snapshot(model, 2)

    changed_element = model.elements[0].model_copy(update={"material": "Steel"})
    second_model = model.model_copy(update={"elements": (changed_element,)})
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

    merge_result = execute_digital_twin_branch_merge(
        history,
        first.snapshot_id,
        second.snapshot_id,
        version=4,
    )

    return {
        "source_history": history,
        "history": merge_result.history,
        "root": root,
        "first": first,
        "second": second,
        "merged": merge_result.merged_snapshot,
        "merge_result": merge_result,
    }


def test_plans_recovery_to_immediate_parent(merged_data):
    data = merged_data

    plan = plan_digital_twin_merge_recovery(
        data["history"],
        data["merged"].snapshot_id,
        data["first"].snapshot_id,
    )

    assert plan.merge_result_snapshot_id == data["merged"].snapshot_id
    assert plan.recovery_target_snapshot_id == data["first"].snapshot_id
    assert plan.merge_result_version == 4
    assert plan.recovery_target_version == 2
    assert plan.comparison.previous_snapshot_id == data["first"].snapshot_id
    assert plan.comparison.current_snapshot_id == data["merged"].snapshot_id


def test_plans_recovery_to_earlier_ancestor(merged_data):
    data = merged_data

    plan = plan_digital_twin_merge_recovery(
        data["history"],
        data["merged"].snapshot_id,
        data["root"].snapshot_id,
    )

    assert plan.recovery_target_snapshot_id == data["root"].snapshot_id
    assert plan.recovery_target_version == 1
    assert len(plan.affected_element_ids) == 1
    assert plan.comparison.modified_elements


def test_preserves_accepted_second_branch_element_ids(merged_data):
    data = merged_data

    plan = plan_digital_twin_merge_recovery(
        data["history"],
        data["merged"].snapshot_id,
        data["root"].snapshot_id,
    )

    assert plan.accepted_second_branch_element_ids == (
        plan.merge_provenance.accepted_second_branch_element_ids
    )


def test_affected_element_ids_are_deterministic_and_sorted(merged_data):
    data = merged_data

    plan = plan_digital_twin_merge_recovery(
        data["history"],
        data["merged"].snapshot_id,
        data["root"].snapshot_id,
    )

    assert plan.affected_element_ids == tuple(sorted(plan.affected_element_ids, key=str))
    assert len(plan.affected_element_ids) == len(set(plan.affected_element_ids))


def test_rejects_merge_result_without_provenance(merged_data):
    data = merged_data

    with pytest.raises(ValueError, match="no merge provenance"):
        plan_digital_twin_merge_recovery(
            data["history"],
            data["first"].snapshot_id,
            data["root"].snapshot_id,
        )


def test_rejects_recovery_target_on_another_branch(merged_data):
    data = merged_data

    with pytest.raises(ValueError, match="must be an ancestor"):
        plan_digital_twin_merge_recovery(
            data["history"],
            data["merged"].snapshot_id,
            data["second"].snapshot_id,
        )


def test_rejects_unknown_merge_result_id(merged_data):
    data = merged_data

    with pytest.raises(KeyError, match="was not found"):
        plan_digital_twin_merge_recovery(
            data["history"],
            uuid4(),
            data["root"].snapshot_id,
        )


def test_rejects_unknown_recovery_target_id(merged_data):
    data = merged_data

    with pytest.raises(KeyError, match="was not found"):
        plan_digital_twin_merge_recovery(
            data["history"],
            data["merged"].snapshot_id,
            uuid4(),
        )


def test_rejects_invalid_history_type():
    with pytest.raises(TypeError, match="history must"):
        plan_digital_twin_merge_recovery(
            object(),
            uuid4(),
            uuid4(),
        )


@pytest.mark.parametrize(
    "argument_name",
    ["merge_result_snapshot_id", "recovery_target_snapshot_id"],
)
def test_rejects_invalid_snapshot_id_type(merged_data, argument_name):
    data = merged_data

    arguments = {
        "history": data["history"],
        "merge_result_snapshot_id": data["merged"].snapshot_id,
        "recovery_target_snapshot_id": data["root"].snapshot_id,
    }
    arguments[argument_name] = "not-a-uuid"

    with pytest.raises(TypeError, match="UUID"):
        plan_digital_twin_merge_recovery(**arguments)


def test_recovery_planning_does_not_mutate_history(merged_data):
    data = merged_data
    history_before = data["history"].model_dump(mode="json")
    source_before = data["source_history"].model_dump(mode="json")

    plan_digital_twin_merge_recovery(
        data["history"],
        data["merged"].snapshot_id,
        data["root"].snapshot_id,
    )

    assert data["history"].model_dump(mode="json") == history_before
    assert data["source_history"].model_dump(mode="json") == source_before


def test_recovery_plan_is_immutable(merged_data):
    data = merged_data

    plan = plan_digital_twin_merge_recovery(
        data["history"],
        data["merged"].snapshot_id,
        data["root"].snapshot_id,
    )

    with pytest.raises(ValidationError):
        plan.merge_result_version = 999


def test_recovery_plan_rejects_inconsistent_affected_ids(merged_data):
    data = merged_data

    plan = plan_digital_twin_merge_recovery(
        data["history"],
        data["merged"].snapshot_id,
        data["root"].snapshot_id,
    )

    payload = plan.model_dump()
    payload["affected_element_ids"] = ()

    with pytest.raises(ValidationError, match="Affected element IDs"):
        DigitalTwinRecoveryPlan.model_validate(payload)


def test_recovery_plan_comparison_identifies_direction(merged_data):
    data = merged_data

    plan = plan_digital_twin_merge_recovery(
        data["history"],
        data["merged"].snapshot_id,
        data["root"].snapshot_id,
    )

    assert plan.comparison.previous_snapshot_id == data["root"].snapshot_id
    assert plan.comparison.current_snapshot_id == data["merged"].snapshot_id
    assert plan.comparison.previous_version < plan.comparison.current_version
