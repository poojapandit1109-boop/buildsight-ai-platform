from pydantic import BaseModel, ConfigDict

from buildsight.digital_twin.building_spatial_validation import (
    validate_building_spatial,
)
from buildsight.digital_twin.recovery_compensation_planning import (
    DigitalTwinRecoveryCompensationPlan,
    plan_digital_twin_recovery_compensation,
)
from buildsight.digital_twin.recovery_execution_planning import (
    RecoveryOperationType,
)
from buildsight.digital_twin.snapshot import (
    DigitalTwinSnapshot,
    create_digital_twin_snapshot,
)
from buildsight.digital_twin.version_history import (
    DigitalTwinRecoveryCompensationProvenance,
    DigitalTwinSnapshotHistoryEntry,
    DigitalTwinVersionHistory,
    create_digital_twin_version_history,
)


class DigitalTwinRecoveryCompensationResult(BaseModel):
    """Immutable result of compensating an executed digital twin recovery."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    compensation_plan: DigitalTwinRecoveryCompensationPlan
    compensated_snapshot: DigitalTwinSnapshot
    provenance: DigitalTwinRecoveryCompensationProvenance
    history: DigitalTwinVersionHistory


def execute_digital_twin_recovery_compensation(
    history: DigitalTwinVersionHistory,
    compensation_plan: DigitalTwinRecoveryCompensationPlan,
    *,
    version: int,
) -> DigitalTwinRecoveryCompensationResult:
    """Create a new snapshot that compensates an executed recovery.

    Existing snapshots are never modified or removed. The resulting snapshot
    is a child of the recovery result and must exactly reproduce the original
    merge-result element state.
    """

    if not isinstance(history, DigitalTwinVersionHistory):
        raise TypeError("history must be a DigitalTwinVersionHistory instance.")

    if not isinstance(compensation_plan, DigitalTwinRecoveryCompensationPlan):
        raise TypeError("compensation_plan must be a DigitalTwinRecoveryCompensationPlan instance.")

    if isinstance(version, bool) or not isinstance(version, int):
        raise ValueError("version must be an integer and cannot be a boolean.")

    maximum_version = max(entry.snapshot.version for entry in history.entries)

    if version <= maximum_version:
        raise ValueError("version must exceed every version in the existing history.")

    if version > 1_000_000_000:
        raise ValueError("version exceeds the supported maximum.")

    entries_by_id = {entry.snapshot.snapshot_id: entry for entry in history.entries}

    original_merge_id = compensation_plan.original_merge_result_snapshot_id
    recovery_result_id = compensation_plan.recovery_result_snapshot_id

    original_entry = entries_by_id.get(original_merge_id)
    recovery_entry = entries_by_id.get(recovery_result_id)

    if original_entry is None or recovery_entry is None:
        raise ValueError("The original merge result and recovery result must exist in history.")

    original_snapshot = original_entry.snapshot
    recovery_snapshot = recovery_entry.snapshot

    if original_snapshot.version != compensation_plan.original_merge_result_version:
        raise ValueError("The original merge result version does not match the plan.")

    if recovery_snapshot.version != compensation_plan.recovery_result_version:
        raise ValueError("The recovery result version does not match the plan.")

    recovery_records = [
        record
        for record in history.recovery_records
        if record.resulting_snapshot_id == recovery_result_id
    ]

    if len(recovery_records) != 1:
        raise ValueError("Compensation requires exactly one recovery provenance record.")

    recovery_provenance = recovery_records[0]

    if (
        recovery_provenance.merge_result_snapshot_id != original_merge_id
        or recovery_provenance.merge_result_version != original_snapshot.version
    ):
        raise ValueError(
            "Recovery provenance does not reference the planned original merge result."
        )

    if any(
        record.recovery_result_snapshot_id == recovery_result_id
        for record in history.compensation_records
    ):
        raise ValueError("This recovery execution has already been compensated.")

    expected_plan = plan_digital_twin_recovery_compensation(
        history,
        recovery_result_id,
    )

    if compensation_plan != expected_plan:
        raise ValueError("The compensation plan is stale or does not match the current history.")

    current_elements = {
        element.element_id: element for element in recovery_snapshot.building_model.elements
    }

    for operation in compensation_plan.operations:
        current_element = current_elements.get(operation.element_id)

        if current_element != operation.expected_current_element:
            raise ValueError(
                f"Compensation precondition failed for element '{operation.element_id}'."
            )

        if operation.operation_type == RecoveryOperationType.REMOVE:
            if current_element is None or operation.target_element is not None:
                raise ValueError("Invalid REMOVE compensation operation.")

            del current_elements[operation.element_id]

        elif operation.operation_type == RecoveryOperationType.RESTORE:
            if operation.target_element is None:
                raise ValueError("RESTORE compensation requires a target element.")

            if operation.target_element.element_id != operation.element_id:
                raise ValueError("RESTORE target element identity does not match.")

            current_elements[operation.element_id] = operation.target_element

        else:
            raise ValueError("Unsupported compensation operation type.")

    resulting_elements = tuple(
        current_elements[element_id] for element_id in sorted(current_elements, key=str)
    )

    original_elements = {
        element.element_id: element for element in original_snapshot.building_model.elements
    }

    if current_elements != original_elements:
        raise ValueError(
            "Compensation result must exactly match the original merge result elements."
        )

    compensated_model = recovery_snapshot.building_model.model_copy(
        update={"elements": resulting_elements}
    )

    original_spatial_report = original_snapshot.spatial_validation_report

    spatial_report = validate_building_spatial(
        compensated_model,
        original_spatial_report.building_bounds,
        original_spatial_report.tolerance,
    )

    if spatial_report.has_errors:
        raise ValueError("Compensation result failed building spatial validation.")

    compensated_snapshot = create_digital_twin_snapshot(
        compensated_model,
        spatial_report,
        original_snapshot.estimation_report,
        version=version,
    )

    history_entry = DigitalTwinSnapshotHistoryEntry(
        snapshot=compensated_snapshot,
        parent_snapshot_id=recovery_snapshot.snapshot_id,
    )

    provenance = DigitalTwinRecoveryCompensationProvenance(
        original_merge_result_snapshot_id=original_snapshot.snapshot_id,
        original_merge_result_version=original_snapshot.version,
        recovery_result_snapshot_id=recovery_snapshot.snapshot_id,
        recovery_result_version=recovery_snapshot.version,
        resulting_snapshot_id=compensated_snapshot.snapshot_id,
        resulting_version=compensated_snapshot.version,
        operation_ids=tuple(operation.operation_id for operation in compensation_plan.operations),
        affected_element_ids=tuple(
            operation.element_id for operation in compensation_plan.operations
        ),
    )

    updated_history = create_digital_twin_version_history(
        (*history.entries, history_entry),
        history.merge_records,
        history.recovery_records,
        (*history.compensation_records, provenance),
    )

    return DigitalTwinRecoveryCompensationResult(
        compensation_plan=compensation_plan,
        compensated_snapshot=compensated_snapshot,
        provenance=provenance,
        history=updated_history,
    )
