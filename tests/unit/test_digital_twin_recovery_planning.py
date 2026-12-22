from uuid import uuid4

import pytest
from pydantic import ValidationError

from buildsight.digital_twin import (
    DigitalTwinRecoveryPlan,
    plan_digital_twin_merge_recovery,
)
from buildsight.digital_twin.building_spatial_validation import (
    BuildingSpatialBounds,
    SpatialFindingCode,
    SpatialFindingSeverity,
    SpatialValidationFinding,
    validate_building_spatial,
)
from buildsight.digital_twin.merge_execution import (
    execute_digital_twin_branch_merge,
)
from buildsight.digital_twin.recovery_readiness import (
    DigitalTwinRecoveryFinding,
    RecoveryReadinessFindingCode,
    RecoveryReadinessSeverity,
    RecoveryReadinessStatus,
    assess_digital_twin_recovery_readiness,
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


# DAY 62 RECOVERY READINESS TESTS


def _make_recovery_readiness_plan(data):
    return plan_digital_twin_merge_recovery(
        data["history"],
        data["merged"].snapshot_id,
        data["root"].snapshot_id,
    )


def test_assesses_valid_recovery_plan_as_ready(merged_data):
    data = merged_data
    plan = _make_recovery_readiness_plan(data)

    report = assess_digital_twin_recovery_readiness(
        data["history"],
        plan,
    )

    assert report.status == RecoveryReadinessStatus.READY
    assert report.merge_result_snapshot_id == data["merged"].snapshot_id
    assert report.recovery_target_snapshot_id == data["root"].snapshot_id
    assert set(report.checked_snapshot_ids) == {
        data["merged"].snapshot_id,
        data["root"].snapshot_id,
    }
    assert report.affected_element_ids == plan.affected_element_ids
    assert report.findings == ()


def test_readiness_assessment_is_deterministic(merged_data):
    data = merged_data
    plan = _make_recovery_readiness_plan(data)

    first = assess_digital_twin_recovery_readiness(data["history"], plan)
    second = assess_digital_twin_recovery_readiness(data["history"], plan)

    assert first.model_dump(mode="json") == second.model_dump(mode="json")


def test_readiness_assessment_does_not_mutate_history_or_plan(merged_data):
    data = merged_data
    plan = _make_recovery_readiness_plan(data)

    history_before = data["history"].model_dump(mode="json")
    plan_before = plan.model_dump(mode="json")

    assess_digital_twin_recovery_readiness(data["history"], plan)

    assert data["history"].model_dump(mode="json") == history_before
    assert plan.model_dump(mode="json") == plan_before


def test_blocks_when_merge_result_is_missing(merged_data):
    data = merged_data
    plan = _make_recovery_readiness_plan(data)

    report = assess_digital_twin_recovery_readiness(
        data["source_history"],
        plan,
    )

    codes = {finding.code for finding in report.findings}

    assert report.status == RecoveryReadinessStatus.BLOCKED
    assert RecoveryReadinessFindingCode.MERGE_RESULT_NOT_FOUND in codes
    assert RecoveryReadinessFindingCode.MERGE_PROVENANCE_MISSING in codes


def test_blocks_when_recovery_target_is_missing(merged_data):
    data = merged_data
    plan = _make_recovery_readiness_plan(data)
    unknown_id = uuid4()

    inconsistent_plan = plan.model_copy(
        update={
            "recovery_target_snapshot_id": unknown_id,
        }
    )

    report = assess_digital_twin_recovery_readiness(
        data["history"],
        inconsistent_plan,
    )

    codes = {finding.code for finding in report.findings}

    assert report.status == RecoveryReadinessStatus.BLOCKED
    assert RecoveryReadinessFindingCode.RECOVERY_TARGET_NOT_FOUND in codes


def test_blocks_when_merge_result_version_does_not_match_plan(merged_data):
    data = merged_data
    plan = _make_recovery_readiness_plan(data)

    inconsistent_plan = plan.model_copy(
        update={
            "merge_result_version": plan.merge_result_version + 1,
        }
    )

    report = assess_digital_twin_recovery_readiness(
        data["history"],
        inconsistent_plan,
    )

    assert report.status == RecoveryReadinessStatus.BLOCKED
    assert RecoveryReadinessFindingCode.MERGE_RESULT_VERSION_MISMATCH in {
        finding.code for finding in report.findings
    }


def test_blocks_when_recovery_target_is_not_an_ancestor(merged_data):
    data = merged_data
    plan = _make_recovery_readiness_plan(data)

    inconsistent_plan = plan.model_copy(
        update={
            "recovery_target_snapshot_id": data["second"].snapshot_id,
            "recovery_target_version": data["second"].version,
        }
    )

    report = assess_digital_twin_recovery_readiness(
        data["history"],
        inconsistent_plan,
    )

    assert report.status == RecoveryReadinessStatus.BLOCKED
    assert RecoveryReadinessFindingCode.RECOVERY_TARGET_NOT_ANCESTOR in {
        finding.code for finding in report.findings
    }


def test_blocks_when_affected_element_ids_do_not_match(merged_data):
    data = merged_data
    plan = _make_recovery_readiness_plan(data)

    inconsistent_plan = plan.model_copy(
        update={
            "affected_element_ids": (),
        }
    )

    report = assess_digital_twin_recovery_readiness(
        data["history"],
        inconsistent_plan,
    )

    assert report.status == RecoveryReadinessStatus.BLOCKED
    assert RecoveryReadinessFindingCode.AFFECTED_ELEMENTS_MISMATCH in {
        finding.code for finding in report.findings
    }


def test_readiness_rejects_invalid_history_type(merged_data):
    plan = _make_recovery_readiness_plan(merged_data)

    with pytest.raises(TypeError, match="history must"):
        assess_digital_twin_recovery_readiness(object(), plan)


def test_rejects_invalid_plan_type(merged_data):
    with pytest.raises(TypeError, match="plan must"):
        assess_digital_twin_recovery_readiness(
            merged_data["history"],
            object(),
        )


def test_readiness_report_is_immutable(merged_data):
    data = merged_data
    plan = _make_recovery_readiness_plan(data)

    report = assess_digital_twin_recovery_readiness(
        data["history"],
        plan,
    )

    with pytest.raises(ValidationError):
        report.status = RecoveryReadinessStatus.BLOCKED


def test_recovery_finding_is_immutable():
    finding = DigitalTwinRecoveryFinding(
        code=RecoveryReadinessFindingCode.SPATIAL_VALIDATION_INFO,
        severity=RecoveryReadinessSeverity.INFO,
        message="Informational spatial finding.",
        affected_element_ids=(),
    )

    with pytest.raises(ValidationError):
        finding.message = "Changed message"


def test_recovery_finding_rejects_unsorted_affected_ids():
    first_id = uuid4()
    second_id = uuid4()

    ordered_ids = tuple(sorted((first_id, second_id), key=str))
    unsorted_ids = tuple(reversed(ordered_ids))

    if unsorted_ids == ordered_ids:
        pytest.skip("Generated UUIDs happened to be in ascending order.")

    with pytest.raises(ValidationError, match="must be sorted"):
        DigitalTwinRecoveryFinding(
            code=RecoveryReadinessFindingCode.SPATIAL_VALIDATION_INFO,
            severity=RecoveryReadinessSeverity.INFO,
            message="Unsorted IDs.",
            affected_element_ids=unsorted_ids,
        )


# DAY 62 SPATIAL READINESS TESTS


def _history_with_spatial_finding(data, snapshot_id, code, severity):
    history = data["history"]

    snapshot = next(
        entry.snapshot for entry in history.entries if entry.snapshot.snapshot_id == snapshot_id
    )

    element_id = snapshot.building_model.elements[0].element_id

    spatial_finding = SpatialValidationFinding(
        code=code,
        severity=severity,
        message="Injected spatial finding for readiness assessment.",
        element_ids=(element_id,),
    )

    spatial_report = snapshot.spatial_validation_report.model_copy(
        update={"findings": (spatial_finding,)}
    )

    updated_snapshot = snapshot.model_copy(update={"spatial_validation_report": spatial_report})

    updated_entries = tuple(
        entry.model_copy(update={"snapshot": updated_snapshot})
        if entry.snapshot.snapshot_id == snapshot_id
        else entry
        for entry in history.entries
    )

    return history.model_copy(update={"entries": updated_entries}), element_id


@pytest.mark.parametrize(
    ("spatial_code", "spatial_severity", "expected_code", "expected_severity", "expected_status"),
    [
        (
            SpatialFindingCode.ELEMENT_OUT_OF_BOUNDS,
            SpatialFindingSeverity.ERROR,
            RecoveryReadinessFindingCode.SPATIAL_VALIDATION_ERROR,
            RecoveryReadinessSeverity.ERROR,
            RecoveryReadinessStatus.BLOCKED,
        ),
        (
            SpatialFindingCode.POTENTIAL_ELEMENT_OVERLAP,
            SpatialFindingSeverity.WARNING,
            RecoveryReadinessFindingCode.SPATIAL_VALIDATION_WARNING,
            RecoveryReadinessSeverity.WARNING,
            RecoveryReadinessStatus.READY_WITH_WARNINGS,
        ),
        (
            SpatialFindingCode.ELEMENT_BOUNDARY_CONTACT,
            SpatialFindingSeverity.INFO,
            RecoveryReadinessFindingCode.SPATIAL_VALIDATION_INFO,
            RecoveryReadinessSeverity.INFO,
            RecoveryReadinessStatus.READY,
        ),
    ],
)
def test_spatial_finding_severity_controls_recovery_readiness(
    merged_data,
    spatial_code,
    spatial_severity,
    expected_code,
    expected_severity,
    expected_status,
):
    data = merged_data

    history, element_id = _history_with_spatial_finding(
        data,
        data["root"].snapshot_id,
        spatial_code,
        spatial_severity,
    )

    plan = plan_digital_twin_merge_recovery(
        history,
        data["merged"].snapshot_id,
        data["root"].snapshot_id,
    )

    report = assess_digital_twin_recovery_readiness(history, plan)

    matching_findings = [finding for finding in report.findings if finding.code == expected_code]

    assert report.status == expected_status
    assert len(matching_findings) == 1

    finding = matching_findings[0]

    assert finding.severity == expected_severity
    assert str(data["root"].snapshot_id) in finding.message
    assert finding.affected_element_ids == (element_id,)


def test_spatial_findings_are_checked_on_recovery_target(merged_data):
    data = merged_data

    history, element_id = _history_with_spatial_finding(
        data,
        data["root"].snapshot_id,
        SpatialFindingCode.ELEMENT_OUT_OF_BOUNDS,
        SpatialFindingSeverity.ERROR,
    )

    plan = plan_digital_twin_merge_recovery(
        history,
        data["merged"].snapshot_id,
        data["root"].snapshot_id,
    )

    report = assess_digital_twin_recovery_readiness(history, plan)

    matching_findings = [
        finding
        for finding in report.findings
        if finding.code == RecoveryReadinessFindingCode.SPATIAL_VALIDATION_ERROR
    ]

    assert report.status == RecoveryReadinessStatus.BLOCKED
    assert len(matching_findings) == 1
    assert str(data["root"].snapshot_id) in matching_findings[0].message
    assert matching_findings[0].affected_element_ids == (element_id,)


def test_merge_result_spatial_error_does_not_block_valid_recovery_target(merged_data):
    data = merged_data

    history, _ = _history_with_spatial_finding(
        data,
        data["merged"].snapshot_id,
        SpatialFindingCode.ELEMENT_OUT_OF_BOUNDS,
        SpatialFindingSeverity.ERROR,
    )

    updated_data = {**data, "history": history}
    plan = _make_recovery_readiness_plan(updated_data)

    report = assess_digital_twin_recovery_readiness(history, plan)

    assert report.status == RecoveryReadinessStatus.READY
    assert not any(
        finding.code == RecoveryReadinessFindingCode.SPATIAL_VALIDATION_ERROR
        for finding in report.findings
    )
