from datetime import UTC, datetime
from uuid import uuid4

import pytest
from pydantic import ValidationError

from buildsight.digital_twin import (
    DigitalTwinRecoveryPlan,
    plan_digital_twin_merge_recovery,
)
from buildsight.digital_twin.audit_chain import (
    GENESIS_HASH,
    create_digital_twin_audit_chain,
    create_digital_twin_audit_event,
    verify_digital_twin_audit_chain,
)
from buildsight.digital_twin.building_spatial_validation import (
    BuildingSpatialBounds,
    SpatialFindingCode,
    SpatialFindingSeverity,
    SpatialValidationFinding,
    validate_building_spatial,
)
from buildsight.digital_twin.lifecycle_audit import (
    append_compensation_audit_event,
    append_merge_audit_event,
    append_recovery_audit_event,
)
from buildsight.digital_twin.merge_execution import (
    execute_digital_twin_branch_merge,
)
from buildsight.digital_twin.recovery_compensation import (
    execute_digital_twin_recovery_compensation,
)
from buildsight.digital_twin.recovery_compensation_planning import (
    DigitalTwinRecoveryCompensationPlan,
    plan_digital_twin_recovery_compensation,
)
from buildsight.digital_twin.recovery_execution import (
    execute_digital_twin_recovery,
)
from buildsight.digital_twin.recovery_execution_planning import (
    DigitalTwinRecoveryExecutionPlan,
    DigitalTwinRecoveryOperation,
    RecoveryOperationType,
    plan_digital_twin_recovery_execution,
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


# DAY 63 RECOVERY EXECUTION PLANNING TESTS


def _make_recovery_execution_inputs(data):
    plan = _make_recovery_readiness_plan(data)
    report = assess_digital_twin_recovery_readiness(data["history"], plan)
    return plan, report


def test_creates_execution_plan_from_ready_recovery(merged_data):
    data = merged_data
    plan, report = _make_recovery_execution_inputs(data)

    execution = plan_digital_twin_recovery_execution(plan, report)

    assert isinstance(execution, DigitalTwinRecoveryExecutionPlan)
    assert execution.merge_result_snapshot_id == plan.merge_result_snapshot_id
    assert execution.merge_result_version == plan.merge_result_version
    assert execution.recovery_target_snapshot_id == plan.recovery_target_snapshot_id
    assert execution.recovery_target_version == plan.recovery_target_version
    assert execution.readiness_status == RecoveryReadinessStatus.READY
    assert len(execution.operations) == len(plan.affected_element_ids)


def test_modified_element_is_restored_to_previous_representation(merged_data):
    data = merged_data
    plan, report = _make_recovery_execution_inputs(data)

    execution = plan_digital_twin_recovery_execution(plan, report)

    assert len(execution.operations) == 1

    operation = execution.operations[0]
    change = plan.comparison.modified_elements[0]

    assert operation.operation_type == RecoveryOperationType.RESTORE
    assert operation.element_id == change.element_id
    assert operation.expected_current_element == change.current_element
    assert operation.target_element == change.previous_element
    assert operation.target_element.material == "Concrete"
    assert operation.expected_current_element.material == "Steel"


def test_execution_plan_operations_are_sorted_by_element_id(merged_data):
    data = merged_data
    plan, report = _make_recovery_execution_inputs(data)

    execution = plan_digital_twin_recovery_execution(plan, report)

    element_ids = tuple(operation.element_id for operation in execution.operations)

    assert element_ids == tuple(sorted(element_ids, key=str))


def test_execution_plan_is_deterministic(merged_data):
    data = merged_data
    plan, report = _make_recovery_execution_inputs(data)

    first = plan_digital_twin_recovery_execution(plan, report)
    second = plan_digital_twin_recovery_execution(plan, report)

    assert first.model_dump(mode="json") == second.model_dump(mode="json")


def test_execution_operation_ids_are_deterministic(merged_data):
    data = merged_data
    plan, report = _make_recovery_execution_inputs(data)

    first = plan_digital_twin_recovery_execution(plan, report)
    second = plan_digital_twin_recovery_execution(plan, report)

    assert tuple(item.operation_id for item in first.operations) == tuple(
        item.operation_id for item in second.operations
    )


def test_execution_operation_ids_are_scoped_to_recovery_plan(merged_data):
    plan, report = _make_recovery_execution_inputs(merged_data)
    another_target_id = uuid4()

    another_plan = plan.model_copy(update={"recovery_target_snapshot_id": another_target_id})
    another_report = report.model_copy(update={"recovery_target_snapshot_id": another_target_id})

    first = plan_digital_twin_recovery_execution(plan, report)
    second = plan_digital_twin_recovery_execution(another_plan, another_report)

    assert len(first.operations) == len(second.operations)
    assert tuple(item.element_id for item in first.operations) == tuple(
        item.element_id for item in second.operations
    )
    assert {item.operation_id for item in first.operations}.isdisjoint(
        {item.operation_id for item in second.operations}
    )


def test_execution_planning_does_not_mutate_recovery_inputs(merged_data):
    data = merged_data
    plan, report = _make_recovery_execution_inputs(data)

    plan_before = plan.model_dump(mode="json")
    report_before = report.model_dump(mode="json")
    history_before = data["history"].model_dump(mode="json")

    plan_digital_twin_recovery_execution(plan, report)

    assert plan.model_dump(mode="json") == plan_before
    assert report.model_dump(mode="json") == report_before
    assert data["history"].model_dump(mode="json") == history_before


def test_execution_planning_accepts_ready_with_warnings(merged_data):
    data = merged_data

    history, _ = _history_with_spatial_finding(
        data,
        data["root"].snapshot_id,
        SpatialFindingCode.POTENTIAL_ELEMENT_OVERLAP,
        SpatialFindingSeverity.WARNING,
    )

    updated_data = {**data, "history": history}
    plan = _make_recovery_readiness_plan(updated_data)
    report = assess_digital_twin_recovery_readiness(history, plan)

    assert report.status == RecoveryReadinessStatus.READY_WITH_WARNINGS

    execution = plan_digital_twin_recovery_execution(plan, report)

    assert execution.readiness_status == RecoveryReadinessStatus.READY_WITH_WARNINGS


def test_execution_planning_rejects_blocked_readiness(merged_data):
    data = merged_data
    plan = _make_recovery_readiness_plan(data)

    blocked_report = assess_digital_twin_recovery_readiness(
        data["source_history"],
        plan,
    )

    assert blocked_report.status == RecoveryReadinessStatus.BLOCKED

    with pytest.raises(ValueError, match="Blocked"):
        plan_digital_twin_recovery_execution(plan, blocked_report)


def test_execution_planning_rejects_mismatched_merge_result_id(merged_data):
    data = merged_data
    plan, report = _make_recovery_execution_inputs(data)

    inconsistent_report = report.model_copy(update={"merge_result_snapshot_id": uuid4()})

    with pytest.raises(ValueError, match="snapshot identities"):
        plan_digital_twin_recovery_execution(plan, inconsistent_report)


def test_execution_planning_rejects_mismatched_recovery_target_id(merged_data):
    data = merged_data
    plan, report = _make_recovery_execution_inputs(data)

    inconsistent_report = report.model_copy(update={"recovery_target_snapshot_id": uuid4()})

    with pytest.raises(ValueError, match="snapshot identities"):
        plan_digital_twin_recovery_execution(plan, inconsistent_report)


def test_execution_planning_rejects_mismatched_affected_element_ids(merged_data):
    data = merged_data
    plan, report = _make_recovery_execution_inputs(data)

    inconsistent_report = report.model_copy(update={"affected_element_ids": ()})

    with pytest.raises(ValueError, match="affected element IDs"):
        plan_digital_twin_recovery_execution(plan, inconsistent_report)


def test_execution_planning_rejects_invalid_plan_type(merged_data):
    _, report = _make_recovery_execution_inputs(merged_data)

    with pytest.raises(TypeError, match="plan must"):
        plan_digital_twin_recovery_execution(object(), report)


def test_execution_planning_rejects_invalid_readiness_report_type(merged_data):
    plan, _ = _make_recovery_execution_inputs(merged_data)

    with pytest.raises(TypeError, match="readiness_report must"):
        plan_digital_twin_recovery_execution(plan, object())


def test_recovery_operation_rejects_mismatched_element_identity(merged_data):
    element = merged_data["root"].building_model.elements[0]

    with pytest.raises(ValidationError, match="must match element_id"):
        DigitalTwinRecoveryOperation(
            operation_id=uuid4(),
            element_id=uuid4(),
            operation_type=RecoveryOperationType.RESTORE,
            target_element=element,
        )


def test_remove_operation_requires_current_element(merged_data):
    with pytest.raises(ValidationError, match="require the current element"):
        DigitalTwinRecoveryOperation(
            operation_id=uuid4(),
            element_id=uuid4(),
            operation_type=RecoveryOperationType.REMOVE,
        )


def test_remove_operation_rejects_target_element(merged_data):
    element = merged_data["root"].building_model.elements[0]

    with pytest.raises(ValidationError, match="cannot have a target element"):
        DigitalTwinRecoveryOperation(
            operation_id=uuid4(),
            element_id=element.element_id,
            operation_type=RecoveryOperationType.REMOVE,
            expected_current_element=element,
            target_element=element,
        )


def test_restore_operation_requires_target_element(merged_data):
    with pytest.raises(ValidationError, match="require a target element"):
        DigitalTwinRecoveryOperation(
            operation_id=uuid4(),
            element_id=uuid4(),
            operation_type=RecoveryOperationType.RESTORE,
        )


def test_recovery_operation_is_immutable(merged_data):
    element = merged_data["root"].building_model.elements[0]

    operation = DigitalTwinRecoveryOperation(
        operation_id=uuid4(),
        element_id=element.element_id,
        operation_type=RecoveryOperationType.RESTORE,
        target_element=element,
    )

    with pytest.raises(ValidationError):
        operation.operation_type = RecoveryOperationType.REMOVE


def test_execution_plan_is_immutable(merged_data):
    data = merged_data
    plan, report = _make_recovery_execution_inputs(data)

    execution = plan_digital_twin_recovery_execution(plan, report)

    with pytest.raises(ValidationError):
        execution.readiness_status = RecoveryReadinessStatus.BLOCKED


def test_execution_plan_rejects_duplicate_element_operations(merged_data):
    data = merged_data
    plan, report = _make_recovery_execution_inputs(data)

    execution = plan_digital_twin_recovery_execution(plan, report)
    operation = execution.operations[0]

    with pytest.raises(ValidationError, match="only one recovery operation"):
        DigitalTwinRecoveryExecutionPlan(
            merge_result_snapshot_id=execution.merge_result_snapshot_id,
            merge_result_version=execution.merge_result_version,
            recovery_target_snapshot_id=execution.recovery_target_snapshot_id,
            recovery_target_version=execution.recovery_target_version,
            readiness_status=execution.readiness_status,
            operations=(operation, operation.model_copy(update={"operation_id": uuid4()})),
        )


# DAY 64 RECOVERY EXECUTION TESTS


def _make_recovery_execution_plan(data):
    recovery_plan, readiness_report = _make_recovery_execution_inputs(data)
    return plan_digital_twin_recovery_execution(recovery_plan, readiness_report)


def test_executes_recovery_into_new_snapshot(merged_data):
    data = merged_data
    execution = _make_recovery_execution_plan(data)

    result = execute_digital_twin_recovery(
        data["history"],
        execution,
        version=5,
    )

    recovered_elements = {
        element.element_id: element for element in result.recovered_snapshot.building_model.elements
    }
    target_elements = {
        element.element_id: element for element in data["first"].building_model.elements
    }

    assert recovered_elements == target_elements
    assert result.recovered_snapshot.snapshot_id != data["merged"].snapshot_id
    assert result.recovered_snapshot.version == 5
    assert (
        result.recovered_snapshot.building_model.model_id == data["merged"].building_model.model_id
    )


def test_recovery_result_is_child_of_merge_result(merged_data):
    data = merged_data
    execution = _make_recovery_execution_plan(data)

    result = execute_digital_twin_recovery(data["history"], execution, version=5)

    recovered_entry = next(
        entry
        for entry in result.history.entries
        if entry.snapshot.snapshot_id == result.recovered_snapshot.snapshot_id
    )

    assert recovered_entry.parent_snapshot_id == data["merged"].snapshot_id


def test_recovery_records_complete_audit_provenance(merged_data):
    data = merged_data
    execution = _make_recovery_execution_plan(data)

    result = execute_digital_twin_recovery(data["history"], execution, version=5)

    assert len(result.history.merge_records) == len(data["history"].merge_records)
    assert len(result.history.recovery_records) == 1
    assert result.provenance == result.history.recovery_records[0]
    assert result.provenance.merge_result_snapshot_id == data["merged"].snapshot_id
    assert result.provenance.recovery_target_snapshot_id == execution.recovery_target_snapshot_id
    assert result.provenance.resulting_snapshot_id == result.recovered_snapshot.snapshot_id
    assert result.provenance.operation_ids == tuple(
        operation.operation_id for operation in execution.operations
    )
    assert result.provenance.affected_element_ids == tuple(
        operation.element_id for operation in execution.operations
    )


def test_recovery_preserves_existing_history_and_snapshots(merged_data):
    data = merged_data
    execution = _make_recovery_execution_plan(data)

    history_before = data["history"].model_dump(mode="json")
    snapshots_before = tuple(
        entry.snapshot.model_dump(mode="json") for entry in data["history"].entries
    )

    result = execute_digital_twin_recovery(data["history"], execution, version=5)

    assert data["history"].model_dump(mode="json") == history_before
    assert (
        tuple(entry.snapshot.model_dump(mode="json") for entry in data["history"].entries)
        == snapshots_before
    )
    assert len(result.history.entries) == len(data["history"].entries) + 1


def test_recovery_rejects_stale_or_altered_operations(merged_data):
    data = merged_data
    execution = _make_recovery_execution_plan(data)
    operation = execution.operations[0]

    altered_operation = operation.model_copy(
        update={"target_element": operation.expected_current_element}
    )
    altered_plan = execution.model_copy(update={"operations": (altered_operation,)})

    with pytest.raises(ValueError, match="does not match the current recovery state"):
        execute_digital_twin_recovery(data["history"], altered_plan, version=5)


def test_recovery_rejects_wrong_merge_result_version(merged_data):
    data = merged_data
    execution = _make_recovery_execution_plan(data)
    altered_plan = execution.model_copy(
        update={"merge_result_version": execution.merge_result_version + 1}
    )

    with pytest.raises(ValueError, match="merge result version is stale"):
        execute_digital_twin_recovery(data["history"], altered_plan, version=5)


def test_recovery_rejects_unknown_snapshot(merged_data):
    data = merged_data
    execution = _make_recovery_execution_plan(data)
    altered_plan = execution.model_copy(update={"merge_result_snapshot_id": uuid4()})

    with pytest.raises((KeyError, ValueError)):
        execute_digital_twin_recovery(data["history"], altered_plan, version=5)


@pytest.mark.parametrize("version", [0, 4, 1_000_000_001])
def test_recovery_rejects_invalid_result_version(merged_data, version):
    data = merged_data
    execution = _make_recovery_execution_plan(data)

    with pytest.raises(ValueError, match="version must exceed all existing versions"):
        execute_digital_twin_recovery(data["history"], execution, version=version)


def test_recovery_rejects_boolean_result_version(merged_data):
    data = merged_data
    execution = _make_recovery_execution_plan(data)

    with pytest.raises(TypeError, match="version must be an integer"):
        execute_digital_twin_recovery(data["history"], execution, version=True)


def test_recovery_rejects_invalid_history_type(merged_data):
    execution = _make_recovery_execution_plan(merged_data)

    with pytest.raises(TypeError, match="history must"):
        execute_digital_twin_recovery(object(), execution, version=5)


def test_recovery_rejects_invalid_execution_plan_type(merged_data):
    with pytest.raises(TypeError, match="execution_plan must"):
        execute_digital_twin_recovery(merged_data["history"], object(), version=5)


def test_recovered_snapshot_spatial_report_matches_recovered_model(merged_data):
    data = merged_data
    execution = _make_recovery_execution_plan(data)

    result = execute_digital_twin_recovery(data["history"], execution, version=5)

    spatial = result.recovered_snapshot.spatial_validation_report
    model = result.recovered_snapshot.building_model

    assert spatial.model_id == model.model_id
    assert spatial.unit == model.unit
    assert {item.element_id for item in spatial.element_bounds} == {
        element.element_id for element in model.elements
    }


def test_history_rejects_recovery_result_that_differs_from_target(merged_data):
    data = merged_data
    execution = _make_recovery_execution_plan(data)

    result = execute_digital_twin_recovery(
        data["history"],
        execution,
        version=5,
    )

    inconsistent_snapshot = result.recovered_snapshot.model_copy(
        update={"building_model": data["merged"].building_model}
    )

    inconsistent_entries = tuple(
        DigitalTwinSnapshotHistoryEntry(
            snapshot=inconsistent_snapshot,
            parent_snapshot_id=entry.parent_snapshot_id,
        )
        if entry.snapshot.snapshot_id == result.recovered_snapshot.snapshot_id
        else entry
        for entry in result.history.entries
    )

    with pytest.raises(
        ValueError,
        match="Recovery result elements must match the recovery target snapshot",
    ):
        create_digital_twin_version_history(
            inconsistent_entries,
            result.history.merge_records,
            result.history.recovery_records,
        )


# DAY 65 RECOVERY COMPENSATION EXECUTION TESTS


def _execute_recovery_compensation(data):
    recovery_result, compensation_plan = _make_recovery_compensation_plan(data)

    compensation_result = execute_digital_twin_recovery_compensation(
        recovery_result.history,
        compensation_plan,
        version=6,
    )

    return recovery_result, compensation_plan, compensation_result


def test_executes_recovery_compensation_and_restores_original_state(merged_data):
    data = merged_data
    recovery_result, compensation_plan, result = _execute_recovery_compensation(data)

    original_elements = data["merged"].building_model.elements

    assert result.compensated_snapshot.version == 6
    assert result.compensated_snapshot.building_model.elements == original_elements
    assert result.compensation_plan == compensation_plan
    assert result.provenance.original_merge_result_snapshot_id == data["merged"].snapshot_id
    assert (
        result.provenance.recovery_result_snapshot_id
        == recovery_result.recovered_snapshot.snapshot_id
    )
    assert result.provenance.resulting_snapshot_id == result.compensated_snapshot.snapshot_id
    assert result.provenance.resulting_version == 6


def test_compensation_preserves_snapshot_history_and_lineage(merged_data):
    data = merged_data
    recovery_result, _, result = _execute_recovery_compensation(data)

    entries_by_id = {entry.snapshot.snapshot_id: entry for entry in result.history.entries}

    original_id = data["merged"].snapshot_id
    recovery_id = recovery_result.recovered_snapshot.snapshot_id
    compensation_id = result.compensated_snapshot.snapshot_id

    assert original_id in entries_by_id
    assert recovery_id in entries_by_id
    assert compensation_id in entries_by_id
    assert entries_by_id[compensation_id].parent_snapshot_id == recovery_id
    assert entries_by_id[recovery_id].parent_snapshot_id == original_id
    assert len(result.history.compensation_records) == 1
    assert result.history.compensation_records[0] == result.provenance


def test_compensation_provenance_records_operations_and_affected_elements(merged_data):
    _, plan, result = _execute_recovery_compensation(merged_data)

    assert result.provenance.operation_ids == tuple(
        operation.operation_id for operation in plan.operations
    )
    assert result.provenance.affected_element_ids == tuple(
        operation.element_id for operation in plan.operations
    )


def test_compensation_execution_does_not_mutate_source_history(merged_data):
    recovery_result, compensation_plan = _make_recovery_compensation_plan(merged_data)

    history_before = recovery_result.history.model_dump(mode="json")

    execute_digital_twin_recovery_compensation(
        recovery_result.history,
        compensation_plan,
        version=6,
    )

    assert recovery_result.history.model_dump(mode="json") == history_before


def test_compensation_result_is_immutable(merged_data):
    _, _, result = _execute_recovery_compensation(merged_data)

    with pytest.raises(ValidationError):
        result.compensated_snapshot = result.compensated_snapshot

    with pytest.raises(ValidationError):
        result.provenance.resulting_version = 999


# DAY 65 RECOVERY COMPENSATION PLANNING TESTS


def _make_recovery_compensation_plan(data):
    recovery_execution = _make_recovery_execution_plan(data)
    recovery_result = execute_digital_twin_recovery(
        data["history"],
        recovery_execution,
        version=5,
    )
    compensation_plan = plan_digital_twin_recovery_compensation(
        recovery_result.history,
        recovery_result.recovered_snapshot.snapshot_id,
    )
    return recovery_result, compensation_plan


def test_plans_compensation_to_restore_original_merge_element(merged_data):
    data = merged_data
    recovery_result, plan = _make_recovery_compensation_plan(data)

    assert plan.original_merge_result_snapshot_id == data["merged"].snapshot_id
    assert plan.recovery_result_snapshot_id == recovery_result.recovered_snapshot.snapshot_id
    assert len(plan.operations) == 1

    operation = plan.operations[0]
    original_element = data["merged"].building_model.elements[0]
    recovered_element = recovery_result.recovered_snapshot.building_model.elements[0]

    assert operation.operation_type == RecoveryOperationType.RESTORE
    assert operation.element_id == original_element.element_id
    assert operation.expected_current_element == recovered_element
    assert operation.target_element == original_element


def test_compensation_plan_is_deterministic(merged_data):
    data = merged_data
    recovery_result = execute_digital_twin_recovery(
        data["history"],
        _make_recovery_execution_plan(data),
        version=5,
    )

    first_plan = plan_digital_twin_recovery_compensation(
        recovery_result.history,
        recovery_result.recovered_snapshot.snapshot_id,
    )
    second_plan = plan_digital_twin_recovery_compensation(
        recovery_result.history,
        recovery_result.recovered_snapshot.snapshot_id,
    )

    assert first_plan == second_plan
    assert tuple(operation.operation_id for operation in first_plan.operations) == tuple(
        operation.operation_id for operation in second_plan.operations
    )


def test_compensation_operation_ids_are_deterministic(merged_data):
    data = merged_data
    recovery_result, first_plan = _make_recovery_compensation_plan(data)

    second_plan = plan_digital_twin_recovery_compensation(
        recovery_result.history,
        recovery_result.recovered_snapshot.snapshot_id,
    )

    assert tuple(operation.operation_id for operation in first_plan.operations) == tuple(
        operation.operation_id for operation in second_plan.operations
    )


def test_compensation_planning_does_not_mutate_history(merged_data):
    data = merged_data
    recovery_result = execute_digital_twin_recovery(
        data["history"],
        _make_recovery_execution_plan(data),
        version=5,
    )

    history_before = recovery_result.history.model_dump(mode="json")

    plan_digital_twin_recovery_compensation(
        recovery_result.history,
        recovery_result.recovered_snapshot.snapshot_id,
    )

    assert recovery_result.history.model_dump(mode="json") == history_before


def test_compensation_plan_is_immutable(merged_data):
    _, plan = _make_recovery_compensation_plan(merged_data)

    with pytest.raises(ValidationError):
        plan.recovery_result_version = 999


def test_compensation_planning_rejects_unknown_recovery_snapshot(merged_data):
    data = merged_data

    with pytest.raises(
        ValueError,
        match="exactly one recorded recovery execution",
    ):
        plan_digital_twin_recovery_compensation(
            data["history"],
            uuid4(),
        )


def test_compensation_planning_rejects_history_without_recovery(merged_data):
    data = merged_data

    with pytest.raises(
        ValueError,
        match="exactly one recorded recovery execution",
    ):
        plan_digital_twin_recovery_compensation(
            data["history"],
            data["merged"].snapshot_id,
        )


def test_compensation_planning_rejects_invalid_history_type():
    with pytest.raises(TypeError, match="history must"):
        plan_digital_twin_recovery_compensation(object(), uuid4())


def test_compensation_planning_rejects_invalid_snapshot_id_type(merged_data):
    data = merged_data
    recovery_result = execute_digital_twin_recovery(
        data["history"],
        _make_recovery_execution_plan(data),
        version=5,
    )

    with pytest.raises(TypeError, match="recovery_result_snapshot_id must be a UUID"):
        plan_digital_twin_recovery_compensation(
            recovery_result.history,
            "not-a-uuid",
        )


def test_compensation_plan_rejects_duplicate_element_operations(merged_data):
    _, plan = _make_recovery_compensation_plan(merged_data)
    operation = plan.operations[0]
    duplicate_element_operation = operation.model_copy(update={"operation_id": uuid4()})

    with pytest.raises(ValidationError, match="one compensation operation"):
        DigitalTwinRecoveryCompensationPlan(
            original_merge_result_snapshot_id=plan.original_merge_result_snapshot_id,
            original_merge_result_version=plan.original_merge_result_version,
            recovery_result_snapshot_id=plan.recovery_result_snapshot_id,
            recovery_result_version=plan.recovery_result_version,
            operations=(operation, duplicate_element_operation),
        )


# DAY 65 RECOVERY COMPENSATION VALIDATION TESTS


def test_compensation_rejects_invalid_history_type(merged_data):
    _, plan = _make_recovery_compensation_plan(merged_data)
    with pytest.raises(TypeError, match="history must be"):
        execute_digital_twin_recovery_compensation(None, plan, version=6)


def test_compensation_rejects_invalid_plan_type(merged_data):
    recovery_result, _ = _make_recovery_compensation_plan(merged_data)
    with pytest.raises(TypeError, match="compensation_plan must be"):
        execute_digital_twin_recovery_compensation(recovery_result.history, None, version=6)


@pytest.mark.parametrize("invalid_version", [True, False, 6.0, "6", None])
def test_compensation_rejects_non_integer_versions(merged_data, invalid_version):
    recovery_result, plan = _make_recovery_compensation_plan(merged_data)
    with pytest.raises(ValueError, match="version must be an integer"):
        execute_digital_twin_recovery_compensation(
            recovery_result.history, plan, version=invalid_version
        )


def test_compensation_rejects_version_not_greater_than_history(merged_data):
    recovery_result, plan = _make_recovery_compensation_plan(merged_data)
    with pytest.raises(ValueError, match="version must exceed"):
        execute_digital_twin_recovery_compensation(recovery_result.history, plan, version=5)


def test_compensation_rejects_version_above_supported_maximum(merged_data):
    recovery_result, plan = _make_recovery_compensation_plan(merged_data)
    with pytest.raises(ValueError, match="supported maximum"):
        execute_digital_twin_recovery_compensation(
            recovery_result.history, plan, version=1_000_000_001
        )


def test_compensation_rejects_altered_plan(merged_data):
    recovery_result, plan = _make_recovery_compensation_plan(merged_data)
    altered_operation = plan.operations[0].model_copy(update={"operation_id": uuid4()})
    altered_plan = plan.model_copy(update={"operations": (altered_operation, *plan.operations[1:])})
    with pytest.raises(ValueError, match="stale or does not match"):
        execute_digital_twin_recovery_compensation(recovery_result.history, altered_plan, version=6)


def test_compensation_rejects_duplicate_execution(merged_data):
    _, plan, result = _execute_recovery_compensation(merged_data)
    with pytest.raises(ValueError, match="already been compensated"):
        execute_digital_twin_recovery_compensation(result.history, plan, version=7)


# DAY 66 LIFECYCLE AUDIT INTEGRATION TESTS


def test_audit_chain_tracks_real_merge_recovery_and_compensation(merged_data):
    data = merged_data

    initial_event = create_digital_twin_audit_event(
        sequence_number=1,
        event_type="merge",
        snapshot_id=data["root"].snapshot_id,
        occurred_at=datetime(2026, 1, 1, tzinfo=UTC),
        previous_hash=GENESIS_HASH,
    )
    original_chain = create_digital_twin_audit_chain((initial_event,))

    merge_result = data["merge_result"]
    after_merge = append_merge_audit_event(original_chain, merge_result)

    recovery_execution = _make_recovery_execution_plan(data)
    recovery_result = execute_digital_twin_recovery(
        data["history"],
        recovery_execution,
        version=5,
    )
    after_recovery = append_recovery_audit_event(
        after_merge,
        recovery_result,
    )

    _, _, compensation_result = _execute_recovery_compensation(data)
    complete_chain = append_compensation_audit_event(
        after_recovery,
        compensation_result,
    )

    assert len(original_chain.events) == 1
    assert len(complete_chain.events) == 4
    assert verify_digital_twin_audit_chain(complete_chain)

    merge_event, recovery_event, compensation_event = complete_chain.events[1:]

    assert merge_event.sequence_number == 2
    assert merge_event.event_type == "merge"
    assert merge_event.snapshot_id == merge_result.merged_snapshot.snapshot_id
    assert set(merge_event.related_snapshot_ids) == {
        merge_result.plan.divergence.first_snapshot_id,
        merge_result.plan.divergence.second_snapshot_id,
    }

    assert recovery_event.sequence_number == 3
    assert recovery_event.event_type == "recovery"
    assert recovery_event.snapshot_id == recovery_result.recovered_snapshot.snapshot_id
    assert set(recovery_event.related_snapshot_ids) == {
        recovery_result.provenance.merge_result_snapshot_id,
        recovery_result.provenance.recovery_target_snapshot_id,
    }

    assert compensation_event.sequence_number == 4
    assert compensation_event.event_type == "compensation"
    assert compensation_event.snapshot_id == compensation_result.compensated_snapshot.snapshot_id
    assert set(compensation_event.related_snapshot_ids) == {
        compensation_result.provenance.original_merge_result_snapshot_id,
        compensation_result.provenance.recovery_result_snapshot_id,
    }

    assert merge_event.previous_hash == initial_event.event_hash
    assert recovery_event.previous_hash == merge_event.event_hash
    assert compensation_event.previous_hash == recovery_event.event_hash
