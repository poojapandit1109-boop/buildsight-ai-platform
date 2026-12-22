from __future__ import annotations

from pydantic import BaseModel, ConfigDict

from buildsight.digital_twin.building_spatial_validation import (
    validate_building_spatial,
)
from buildsight.digital_twin.navigation import get_snapshot
from buildsight.digital_twin.recovery_execution_planning import (
    DigitalTwinRecoveryExecutionPlan,
    RecoveryOperationType,
    plan_digital_twin_recovery_execution,
)
from buildsight.digital_twin.recovery_planning import (
    plan_digital_twin_merge_recovery,
)
from buildsight.digital_twin.recovery_readiness import (
    RecoveryReadinessStatus,
    assess_digital_twin_recovery_readiness,
)
from buildsight.digital_twin.snapshot import (
    DigitalTwinSnapshot,
    create_digital_twin_snapshot,
)
from buildsight.digital_twin.version_history import (
    DigitalTwinRecoveryProvenance,
    DigitalTwinSnapshotHistoryEntry,
    DigitalTwinVersionHistory,
    create_digital_twin_version_history,
)
from buildsight.geometry.model_3d import BuildingModel3D


class DigitalTwinRecoveryExecutionResult(BaseModel):
    """Immutable result of executing a recovery into a new snapshot."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    execution_plan: DigitalTwinRecoveryExecutionPlan
    recovered_snapshot: DigitalTwinSnapshot
    provenance: DigitalTwinRecoveryProvenance
    history: DigitalTwinVersionHistory


def execute_digital_twin_recovery(
    history: DigitalTwinVersionHistory,
    execution_plan: DigitalTwinRecoveryExecutionPlan,
    *,
    version: int,
) -> DigitalTwinRecoveryExecutionResult:
    """Execute a validated recovery without modifying existing snapshots.

    The recovered snapshot is appended as a child of the merge result.
    Existing merge and recovery provenance records are preserved.
    """

    if not isinstance(history, DigitalTwinVersionHistory):
        raise TypeError("history must be a DigitalTwinVersionHistory instance.")

    if not isinstance(execution_plan, DigitalTwinRecoveryExecutionPlan):
        raise TypeError("execution_plan must be a DigitalTwinRecoveryExecutionPlan instance.")

    if isinstance(version, bool) or not isinstance(version, int):
        raise TypeError("version must be an integer.")

    highest_version = max(entry.snapshot.version for entry in history.entries)

    if version <= highest_version or version > 1_000_000_000:
        raise ValueError("version must exceed all existing versions and be valid.")

    if execution_plan.readiness_status == RecoveryReadinessStatus.BLOCKED:
        raise ValueError("Blocked recovery plans cannot be executed.")

    merge_snapshot = get_snapshot(
        history,
        execution_plan.merge_result_snapshot_id,
    )
    target_snapshot = get_snapshot(
        history,
        execution_plan.recovery_target_snapshot_id,
    )

    if merge_snapshot.version != execution_plan.merge_result_version:
        raise ValueError("Execution plan merge result version is stale.")

    if target_snapshot.version != execution_plan.recovery_target_version:
        raise ValueError("Execution plan recovery target version is stale.")

    # Rebuild every planning stage from current history. This rejects stale,
    # altered, or fabricated operation specifications before applying them.
    recovery_plan = plan_digital_twin_merge_recovery(
        history,
        merge_snapshot.snapshot_id,
        target_snapshot.snapshot_id,
    )
    readiness_report = assess_digital_twin_recovery_readiness(
        history,
        recovery_plan,
    )

    if readiness_report.status == RecoveryReadinessStatus.BLOCKED:
        raise ValueError("Current recovery readiness is blocked.")

    expected_execution_plan = plan_digital_twin_recovery_execution(
        recovery_plan,
        readiness_report,
    )

    if expected_execution_plan != execution_plan:
        raise ValueError("Execution plan does not match the current recovery state and operations.")

    source_model = merge_snapshot.building_model
    elements = {element.element_id: element for element in source_model.elements}

    for operation in execution_plan.operations:
        current_element = elements.get(operation.element_id)

        if current_element != operation.expected_current_element:
            raise ValueError(f"Recovery precondition failed for element {operation.element_id}.")

        if operation.operation_type == RecoveryOperationType.REMOVE:
            if current_element is None:
                raise ValueError(f"Cannot remove missing element {operation.element_id}.")

            del elements[operation.element_id]

        elif operation.operation_type == RecoveryOperationType.RESTORE:
            if operation.target_element is None:
                raise ValueError(
                    f"Restore operation has no target for element {operation.element_id}."
                )

            elements[operation.element_id] = operation.target_element

        else:
            raise ValueError(f"Unsupported recovery operation type: {operation.operation_type}.")

    recovered_elements = tuple(elements.values())

    recovered_model = BuildingModel3D(
        model_id=source_model.model_id,
        name=source_model.name,
        unit=source_model.unit,
        elements=recovered_elements,
    )

    spatial_report = validate_building_spatial(
        recovered_model,
        merge_snapshot.spatial_validation_report.building_bounds,
        merge_snapshot.spatial_validation_report.tolerance,
    )

    elements_changed = recovered_elements != source_model.elements

    recovered_snapshot = create_digital_twin_snapshot(
        recovered_model,
        spatial_report,
        None if elements_changed else merge_snapshot.estimation_report,
        version=version,
    )

    entry = DigitalTwinSnapshotHistoryEntry(
        snapshot=recovered_snapshot,
        parent_snapshot_id=merge_snapshot.snapshot_id,
    )

    provenance = DigitalTwinRecoveryProvenance(
        merge_result_snapshot_id=merge_snapshot.snapshot_id,
        merge_result_version=merge_snapshot.version,
        recovery_target_snapshot_id=target_snapshot.snapshot_id,
        recovery_target_version=target_snapshot.version,
        resulting_snapshot_id=recovered_snapshot.snapshot_id,
        resulting_version=recovered_snapshot.version,
        operation_ids=tuple(operation.operation_id for operation in execution_plan.operations),
        affected_element_ids=tuple(operation.element_id for operation in execution_plan.operations),
    )

    updated_history = create_digital_twin_version_history(
        (*history.entries, entry),
        history.merge_records,
        (*history.recovery_records, provenance),
    )

    return DigitalTwinRecoveryExecutionResult(
        execution_plan=execution_plan,
        recovered_snapshot=recovered_snapshot,
        provenance=provenance,
        history=updated_history,
    )
