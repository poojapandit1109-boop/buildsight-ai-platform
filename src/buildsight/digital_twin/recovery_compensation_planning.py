from __future__ import annotations

from uuid import UUID, uuid5

from pydantic import BaseModel, ConfigDict, Field, model_validator

from buildsight.digital_twin.comparison import compare_digital_twin_snapshots
from buildsight.digital_twin.recovery_execution_planning import RecoveryOperationType
from buildsight.digital_twin.version_history import DigitalTwinVersionHistory
from buildsight.geometry.model_3d import BuildingElement3D

_COMPENSATION_OPERATION_NAMESPACE = UUID("6f6e9b72-2c51-4b3a-9e7a-3d7c7a4b8f21")


class DigitalTwinRecoveryCompensationOperation(BaseModel):
    """Immutable operation that reverses one recovery element change."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    operation_id: UUID
    element_id: UUID
    operation_type: RecoveryOperationType
    expected_current_element: BuildingElement3D | None = None
    target_element: BuildingElement3D | None = None

    @model_validator(mode="after")
    def validate_operation_consistency(self):
        for element in (self.expected_current_element, self.target_element):
            if element is not None and element.element_id != self.element_id:
                raise ValueError("Operation element representations must match element_id.")

        if self.operation_type == RecoveryOperationType.REMOVE:
            if self.expected_current_element is None:
                raise ValueError("Remove operations require the current element.")

            if self.target_element is not None:
                raise ValueError("Remove operations cannot have a target element.")

        elif self.operation_type == RecoveryOperationType.RESTORE:
            if self.target_element is None:
                raise ValueError("Restore operations require a target element.")

        return self


class DigitalTwinRecoveryCompensationPlan(BaseModel):
    """Immutable specification for compensating one recovery execution."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    original_merge_result_snapshot_id: UUID
    original_merge_result_version: int = Field(ge=1)

    recovery_result_snapshot_id: UUID
    recovery_result_version: int = Field(ge=1)

    operations: tuple[DigitalTwinRecoveryCompensationOperation, ...] = ()

    @model_validator(mode="after")
    def validate_compensation_plan(self):
        if self.original_merge_result_snapshot_id == self.recovery_result_snapshot_id:
            raise ValueError("Original merge and recovery result snapshots must differ.")

        if self.recovery_result_version <= self.original_merge_result_version:
            raise ValueError("Recovery result version must exceed original merge result version.")

        operation_ids = tuple(operation.operation_id for operation in self.operations)
        element_ids = tuple(operation.element_id for operation in self.operations)

        if len(operation_ids) != len(set(operation_ids)):
            raise ValueError("Compensation operation IDs must be unique.")

        if len(element_ids) != len(set(element_ids)):
            raise ValueError("Each element may have only one compensation operation.")

        if element_ids != tuple(sorted(element_ids, key=str)):
            raise ValueError("Compensation operations must be sorted by element ID.")

        return self


def _create_compensation_operation(
    *,
    original_merge_result_snapshot_id: UUID,
    recovery_result_snapshot_id: UUID,
    element_id: UUID,
    operation_type: RecoveryOperationType,
    expected_current_element: BuildingElement3D | None,
    target_element: BuildingElement3D | None,
) -> DigitalTwinRecoveryCompensationOperation:
    operation_id = uuid5(
        _COMPENSATION_OPERATION_NAMESPACE,
        (
            f"{original_merge_result_snapshot_id}:"
            f"{recovery_result_snapshot_id}:"
            f"{operation_type.value}:{element_id}"
        ),
    )

    return DigitalTwinRecoveryCompensationOperation(
        operation_id=operation_id,
        element_id=element_id,
        operation_type=operation_type,
        expected_current_element=expected_current_element,
        target_element=target_element,
    )


def plan_digital_twin_recovery_compensation(
    history: DigitalTwinVersionHistory,
    recovery_result_snapshot_id: UUID,
) -> DigitalTwinRecoveryCompensationPlan:
    """Plan deterministic compensation without mutating version history."""

    if not isinstance(history, DigitalTwinVersionHistory):
        raise TypeError("history must be a DigitalTwinVersionHistory instance.")

    if not isinstance(recovery_result_snapshot_id, UUID):
        raise TypeError("recovery_result_snapshot_id must be a UUID.")

    matching_records = [
        record
        for record in history.recovery_records
        if record.resulting_snapshot_id == recovery_result_snapshot_id
    ]

    if len(matching_records) != 1:
        raise ValueError("Compensation requires exactly one recorded recovery execution.")

    recovery_record = matching_records[0]

    if any(
        record.recovery_result_snapshot_id == recovery_result_snapshot_id
        for record in history.compensation_records
    ):
        raise ValueError("This recovery result has already been compensated.")

    entries_by_id = {entry.snapshot.snapshot_id: entry for entry in history.entries}

    original_entry = entries_by_id.get(recovery_record.merge_result_snapshot_id)
    recovery_entry = entries_by_id.get(recovery_result_snapshot_id)

    if original_entry is None or recovery_entry is None:
        raise ValueError("Original merge result and recovery result must exist in history.")

    if original_entry.snapshot.version != recovery_record.merge_result_version:
        raise ValueError("Original merge result version does not match provenance.")

    if recovery_entry.snapshot.version != recovery_record.resulting_version:
        raise ValueError("Recovery result version does not match provenance.")

    comparison = compare_digital_twin_snapshots(
        recovery_entry.snapshot,
        original_entry.snapshot,
    )

    operations = []

    for change in (
        *comparison.added_elements,
        *comparison.removed_elements,
        *comparison.modified_elements,
    ):
        if change.change_type.value == "removed":
            operation_type = RecoveryOperationType.REMOVE
            expected_current_element = change.previous_element
            target_element = None
        else:
            operation_type = RecoveryOperationType.RESTORE
            expected_current_element = change.previous_element
            target_element = change.current_element

        operations.append(
            _create_compensation_operation(
                original_merge_result_snapshot_id=(recovery_record.merge_result_snapshot_id),
                recovery_result_snapshot_id=recovery_result_snapshot_id,
                element_id=change.element_id,
                operation_type=operation_type,
                expected_current_element=expected_current_element,
                target_element=target_element,
            )
        )

    operations.sort(key=lambda operation: str(operation.element_id))

    return DigitalTwinRecoveryCompensationPlan(
        original_merge_result_snapshot_id=recovery_record.merge_result_snapshot_id,
        original_merge_result_version=recovery_record.merge_result_version,
        recovery_result_snapshot_id=recovery_result_snapshot_id,
        recovery_result_version=recovery_record.resulting_version,
        operations=tuple(operations),
    )
