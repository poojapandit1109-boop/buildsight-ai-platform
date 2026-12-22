from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from pydantic import ValidationError

from buildsight.digital_twin.audit_chain import (
    GENESIS_HASH,
    DigitalTwinAuditChain,
    DigitalTwinAuditEvent,
    append_digital_twin_audit_event,
    create_digital_twin_audit_chain,
    create_digital_twin_audit_event,
    verify_digital_twin_audit_chain,
)


def _event(
    sequence_number=1,
    event_type="merge",
    previous_hash=GENESIS_HASH,
    occurred_at=None,
):
    return create_digital_twin_audit_event(
        sequence_number=sequence_number,
        event_type=event_type,
        snapshot_id=uuid4(),
        occurred_at=occurred_at or datetime(2026, 1, 1, tzinfo=UTC),
        previous_hash=previous_hash,
    )


def test_first_event_uses_genesis_hash():
    event = _event()

    assert event.sequence_number == 1
    assert event.previous_hash == GENESIS_HASH
    assert len(event.event_hash) == 64


def test_event_hash_is_deterministic_for_identical_inputs():
    event_id = uuid4()
    snapshot_id = uuid4()
    timestamp = datetime(2026, 1, 1, tzinfo=UTC)

    first = create_digital_twin_audit_event(
        event_id=event_id,
        sequence_number=1,
        event_type="merge",
        snapshot_id=snapshot_id,
        occurred_at=timestamp,
    )
    second = create_digital_twin_audit_event(
        event_id=event_id,
        sequence_number=1,
        event_type="merge",
        snapshot_id=snapshot_id,
        occurred_at=timestamp,
    )

    assert first.event_hash == second.event_hash


def test_event_rejects_naive_timestamp():
    with pytest.raises(ValueError, match="timezone-aware"):
        _event(occurred_at=datetime(2026, 1, 1))


def test_event_rejects_duplicate_related_snapshot_ids():
    snapshot_id = uuid4()

    with pytest.raises(ValueError, match="unique"):
        create_digital_twin_audit_event(
            sequence_number=1,
            event_type="merge",
            snapshot_id=uuid4(),
            related_snapshot_ids=(snapshot_id, snapshot_id),
            occurred_at=datetime(2026, 1, 1, tzinfo=UTC),
        )


def test_event_rejects_invalid_hash():
    with pytest.raises(ValidationError):
        DigitalTwinAuditEvent(
            sequence_number=1,
            event_type="merge",
            snapshot_id=uuid4(),
            occurred_at=datetime(2026, 1, 1, tzinfo=UTC),
            previous_hash="invalid",
            event_hash="invalid",
        )


def test_event_rejects_modified_payload():
    event = _event()

    with pytest.raises(ValidationError, match="hash"):
        DigitalTwinAuditEvent(
            **{
                **event.model_dump(),
                "event_type": "recovery",
            }
        )


def test_chain_accepts_single_event():
    chain = create_digital_twin_audit_chain((_event(),))

    assert len(chain.events) == 1
    assert verify_digital_twin_audit_chain(chain)


def test_chain_rejects_noncontiguous_sequence():
    first = _event()
    second = _event(
        sequence_number=3,
        previous_hash=first.event_hash,
    )

    with pytest.raises(ValidationError, match="contiguous"):
        DigitalTwinAuditChain(events=(first, second))


def test_chain_rejects_broken_previous_hash():
    first = _event()
    second = _event(sequence_number=2, previous_hash=GENESIS_HASH)

    with pytest.raises(ValidationError, match="previous-hash"):
        DigitalTwinAuditChain(events=(first, second))


def test_chain_rejects_duplicate_event_ids():
    event_id = uuid4()
    timestamp = datetime(2026, 1, 1, tzinfo=UTC)

    first = create_digital_twin_audit_event(
        event_id=event_id,
        sequence_number=1,
        event_type="merge",
        snapshot_id=uuid4(),
        occurred_at=timestamp,
    )
    second = create_digital_twin_audit_event(
        event_id=event_id,
        sequence_number=2,
        event_type="recovery",
        snapshot_id=uuid4(),
        occurred_at=timestamp + timedelta(seconds=1),
        previous_hash=first.event_hash,
    )

    with pytest.raises(ValidationError, match="unique"):
        DigitalTwinAuditChain(events=(first, second))


def test_append_returns_new_chain_and_preserves_original():
    first = _event()
    original = create_digital_twin_audit_chain((first,))

    updated = append_digital_twin_audit_event(
        original,
        event_type="recovery",
        snapshot_id=uuid4(),
        occurred_at=datetime(2026, 1, 1, 0, 0, 1, tzinfo=UTC),
    )

    assert len(original.events) == 1
    assert len(updated.events) == 2
    assert updated.events[1].sequence_number == 2
    assert updated.events[1].previous_hash == first.event_hash
    assert verify_digital_twin_audit_chain(updated)


def test_append_supports_compensation_event():
    first = _event()
    chain = create_digital_twin_audit_chain((first,))

    updated = append_digital_twin_audit_event(
        chain,
        event_type="compensation",
        snapshot_id=uuid4(),
        related_snapshot_ids=(first.snapshot_id,),
        occurred_at=datetime(2026, 1, 1, 0, 0, 2, tzinfo=UTC),
    )

    assert updated.events[-1].event_type == "compensation"
    assert updated.events[-1].related_snapshot_ids == (first.snapshot_id,)


def test_chain_rejects_empty_events():
    with pytest.raises(ValueError, match="at least one"):
        create_digital_twin_audit_chain(())


def test_chain_rejects_invalid_event_type():
    with pytest.raises(ValueError, match="Unsupported"):
        create_digital_twin_audit_event(
            sequence_number=1,
            event_type="delete",
            snapshot_id=uuid4(),
        )


def test_factory_rejects_boolean_sequence_number():
    with pytest.raises(TypeError, match="integer"):
        _event(sequence_number=True)


def test_factory_rejects_invalid_previous_hash():
    with pytest.raises(ValueError, match="SHA-256"):
        create_digital_twin_audit_event(
            sequence_number=1,
            event_type="merge",
            snapshot_id=uuid4(),
            previous_hash="bad-hash",
        )


def test_append_rejects_invalid_chain_type():
    with pytest.raises(TypeError, match="DigitalTwinAuditChain"):
        append_digital_twin_audit_event(
            None,
            event_type="merge",
            snapshot_id=uuid4(),
        )


def test_chain_model_is_immutable():
    chain = create_digital_twin_audit_chain((_event(),))

    with pytest.raises(ValidationError):
        chain.events = ()


def test_event_model_is_immutable():
    event = _event()

    with pytest.raises(ValidationError):
        event.sequence_number = 2


def test_verifier_rejects_wrong_input_type():
    with pytest.raises(TypeError, match="DigitalTwinAuditChain"):
        verify_digital_twin_audit_chain(None)


def test_verifier_detects_tampered_chain_copy():
    first = _event()
    chain = create_digital_twin_audit_chain((first,))

    tampered_event = first.model_copy(update={"event_hash": "f" * 64})
    tampered_chain = chain.model_copy(update={"events": (tampered_event,)})

    with pytest.raises(ValidationError, match="hash"):
        verify_digital_twin_audit_chain(tampered_chain)
