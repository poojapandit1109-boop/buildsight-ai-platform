"""Audit integration for completed digital twin lifecycle operations."""

from buildsight.digital_twin.audit_chain import (
    DigitalTwinAuditChain,
    append_digital_twin_audit_event,
)
from buildsight.digital_twin.merge_execution import DigitalTwinBranchMergeResult
from buildsight.digital_twin.recovery_compensation import (
    DigitalTwinRecoveryCompensationResult,
)
from buildsight.digital_twin.recovery_execution import (
    DigitalTwinRecoveryExecutionResult,
)


def append_merge_audit_event(
    chain: DigitalTwinAuditChain,
    result: DigitalTwinBranchMergeResult,
) -> DigitalTwinAuditChain:
    """Append an audit event for a successfully completed branch merge."""
    if not isinstance(chain, DigitalTwinAuditChain):
        raise TypeError("chain must be a DigitalTwinAuditChain instance.")

    if not isinstance(result, DigitalTwinBranchMergeResult):
        raise TypeError("result must be a DigitalTwinBranchMergeResult instance.")

    plan = result.plan

    return append_digital_twin_audit_event(
        chain,
        event_type="merge",
        snapshot_id=result.merged_snapshot.snapshot_id,
        related_snapshot_ids=(
            plan.divergence.first_snapshot_id,
            plan.divergence.second_snapshot_id,
        ),
    )


def append_recovery_audit_event(
    chain: DigitalTwinAuditChain,
    result: DigitalTwinRecoveryExecutionResult,
) -> DigitalTwinAuditChain:
    """Append an audit event for a successfully completed recovery."""
    if not isinstance(chain, DigitalTwinAuditChain):
        raise TypeError("chain must be a DigitalTwinAuditChain instance.")

    if not isinstance(result, DigitalTwinRecoveryExecutionResult):
        raise TypeError("result must be a DigitalTwinRecoveryExecutionResult instance.")

    return append_digital_twin_audit_event(
        chain,
        event_type="recovery",
        snapshot_id=result.recovered_snapshot.snapshot_id,
        related_snapshot_ids=(
            result.provenance.merge_result_snapshot_id,
            result.provenance.recovery_target_snapshot_id,
        ),
    )


def append_compensation_audit_event(
    chain: DigitalTwinAuditChain,
    result: DigitalTwinRecoveryCompensationResult,
) -> DigitalTwinAuditChain:
    """Append an audit event for a successfully completed compensation."""
    if not isinstance(chain, DigitalTwinAuditChain):
        raise TypeError("chain must be a DigitalTwinAuditChain instance.")

    if not isinstance(result, DigitalTwinRecoveryCompensationResult):
        raise TypeError("result must be a DigitalTwinRecoveryCompensationResult instance.")

    return append_digital_twin_audit_event(
        chain,
        event_type="compensation",
        snapshot_id=result.compensated_snapshot.snapshot_id,
        related_snapshot_ids=(
            result.provenance.original_merge_result_snapshot_id,
            result.provenance.recovery_result_snapshot_id,
        ),
    )
