from __future__ import annotations

from enum import StrEnum
from uuid import UUID, uuid5

from pydantic import BaseModel, ConfigDict, Field, model_validator

from buildsight.digital_twin.comparison import (
    DigitalTwinElementChangeType,
)
from buildsight.digital_twin.recovery_planning import DigitalTwinRecoveryPlan
from buildsight.digital_twin.recovery_readiness import (
    DigitalTwinRecoveryReadinessReport,
    RecoveryReadinessStatus,
)
from buildsight.geometry.model_3d import BuildingElement3D

_RECOVERY_OPERATION_NAMESPACE = UUID("e4f0c631-9c71-4e80-8f25-6e8a0c5c4d19")


class RecoveryOperationType(StrEnum):
    """Element-level operation required to restore a recovery target."""

    REMOVE = "remove"
    RESTORE = "restore"


class DigitalTwinRecoveryOperation(BaseModel):
    """Immutable, deterministic operation for one building element."""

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


class DigitalTwinRecoveryExecutionPlan(BaseModel):
    """Immutable execution specification; does not execute or mutate recovery."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    merge_result_snapshot_id: UUID
    merge_result_version: int = Field(ge=1)

    recovery_target_snapshot_id: UUID
    recovery_target_version: int = Field(ge=1)

    readiness_status: RecoveryReadinessStatus

    operations: tuple[DigitalTwinRecoveryOperation, ...] = ()

    @model_validator(mode="after")
    def validate_execution_plan(self):
        if self.merge_result_snapshot_id == self.recovery_target_snapshot_id:
            raise ValueError("Execution source and target snapshots must differ.")

        if self.merge_result_version <= self.recovery_target_version:
            raise ValueError("Merge result version must exceed recovery target version.")

        operation_ids = tuple(operation.operation_id for operation in self.operations)
        element_ids = tuple(operation.element_id for operation in self.operations)

        if len(element_ids) != len(set(element_ids)):
            raise ValueError("Each element may have only one recovery operation.")

        if len(operation_ids) != len(set(operation_ids)):
            raise ValueError("Execution operation IDs must be unique.")

        if element_ids != tuple(sorted(element_ids, key=str)):
            raise ValueError("Recovery operations must be sorted by element ID.")

        if self.readiness_status == RecoveryReadinessStatus.BLOCKED:
            raise ValueError("Blocked readiness reports cannot produce execution plans.")

        return self


def _create_recovery_operation(
    change_type: DigitalTwinElementChangeType,
    merge_result_snapshot_id: UUID,
    recovery_target_snapshot_id: UUID,
    element_id: UUID,
    expected_current_element: BuildingElement3D | None,
    target_element: BuildingElement3D | None,
) -> DigitalTwinRecoveryOperation:
    if change_type == DigitalTwinElementChangeType.ADDED:
        operation_type = RecoveryOperationType.REMOVE
    else:
        operation_type = RecoveryOperationType.RESTORE

    operation_id = uuid5(
        _RECOVERY_OPERATION_NAMESPACE,
        (
            f"{merge_result_snapshot_id}:{recovery_target_snapshot_id}:"
            f"{operation_type.value}:{element_id}"
        ),
    )

    return DigitalTwinRecoveryOperation(
        operation_id=operation_id,
        element_id=element_id,
        operation_type=operation_type,
        expected_current_element=expected_current_element,
        target_element=target_element,
    )


def plan_digital_twin_recovery_execution(
    plan: DigitalTwinRecoveryPlan,
    readiness_report: DigitalTwinRecoveryReadinessReport,
) -> DigitalTwinRecoveryExecutionPlan:
    """Create deterministic recovery operations without executing them."""

    if not isinstance(plan, DigitalTwinRecoveryPlan):
        raise TypeError("plan must be a DigitalTwinRecoveryPlan instance.")

    if not isinstance(readiness_report, DigitalTwinRecoveryReadinessReport):
        raise TypeError("readiness_report must be a DigitalTwinRecoveryReadinessReport instance.")

    if readiness_report.status == RecoveryReadinessStatus.BLOCKED:
        raise ValueError("Blocked recovery plans cannot be prepared for execution.")

    if (
        readiness_report.merge_result_snapshot_id != plan.merge_result_snapshot_id
        or readiness_report.recovery_target_snapshot_id != plan.recovery_target_snapshot_id
    ):
        raise ValueError("Readiness report snapshot identities do not match the recovery plan.")

    if readiness_report.affected_element_ids != plan.affected_element_ids:
        raise ValueError("Readiness report affected element IDs do not match the recovery plan.")

    operations = []

    for change in (
        *plan.comparison.added_elements,
        *plan.comparison.removed_elements,
        *plan.comparison.modified_elements,
    ):
        operations.append(
            _create_recovery_operation(
                change_type=change.change_type,
                merge_result_snapshot_id=plan.merge_result_snapshot_id,
                recovery_target_snapshot_id=plan.recovery_target_snapshot_id,
                element_id=change.element_id,
                expected_current_element=change.current_element,
                target_element=change.previous_element,
            )
        )

    operations.sort(key=lambda operation: str(operation.element_id))

    return DigitalTwinRecoveryExecutionPlan(
        merge_result_snapshot_id=plan.merge_result_snapshot_id,
        merge_result_version=plan.merge_result_version,
        recovery_target_snapshot_id=plan.recovery_target_snapshot_id,
        recovery_target_version=plan.recovery_target_version,
        readiness_status=readiness_report.status,
        operations=tuple(operations),
    )
