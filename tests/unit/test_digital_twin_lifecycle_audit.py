from datetime import UTC, datetime
from uuid import uuid4

import pytest

from buildsight.digital_twin.audit_chain import (
    GENESIS_HASH,
    append_digital_twin_audit_event,
    create_digital_twin_audit_chain,
    create_digital_twin_audit_event,
    verify_digital_twin_audit_chain,
)
from buildsight.digital_twin.lifecycle_audit import (
    append_compensation_audit_event,
    append_merge_audit_event,
    append_recovery_audit_event,
)


def _chain():
    event = create_digital_twin_audit_event(
        sequence_number=1,
        event_type="merge",
        snapshot_id=uuid4(),
        occurred_at=datetime(2026, 1, 1, tzinfo=UTC),
        previous_hash=GENESIS_HASH,
    )
    return create_digital_twin_audit_chain((event,))


def test_lifecycle_audit_functions_are_publicly_importable():
    assert callable(append_merge_audit_event)
    assert callable(append_recovery_audit_event)
    assert callable(append_compensation_audit_event)


def test_lifecycle_audit_rejects_invalid_chain():
    with pytest.raises(TypeError, match="DigitalTwinAuditChain"):
        append_merge_audit_event(None, None)

    with pytest.raises(TypeError, match="DigitalTwinAuditChain"):
        append_recovery_audit_event(None, None)

    with pytest.raises(TypeError, match="DigitalTwinAuditChain"):
        append_compensation_audit_event(None, None)


def test_lifecycle_audit_rejects_invalid_result():
    chain = _chain()

    with pytest.raises(TypeError, match="DigitalTwinBranchMergeResult"):
        append_merge_audit_event(chain, None)

    with pytest.raises(TypeError, match="DigitalTwinRecoveryExecutionResult"):
        append_recovery_audit_event(chain, None)

    with pytest.raises(TypeError, match="DigitalTwinRecoveryCompensationResult"):
        append_compensation_audit_event(chain, None)


def test_audit_chain_append_remains_immutable():
    original = _chain()

    updated = append_digital_twin_audit_event(
        original,
        event_type="recovery",
        snapshot_id=uuid4(),
    )

    assert len(original.events) == 1
    assert len(updated.events) == 2
    assert verify_digital_twin_audit_chain(updated)
