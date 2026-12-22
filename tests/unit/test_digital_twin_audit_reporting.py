from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from pydantic import ValidationError

from buildsight.digital_twin.audit_chain import (
    GENESIS_HASH,
    append_digital_twin_audit_event,
    create_digital_twin_audit_chain,
    create_digital_twin_audit_event,
)
from buildsight.digital_twin.audit_reporting import (
    ALL_AUDIT_EVENT_TYPES,
    DigitalTwinAuditQuery,
    generate_digital_twin_audit_compliance_report,
    query_digital_twin_audit_events,
)


def _chain():
    timestamp = datetime(2026, 1, 1, tzinfo=UTC)
    first = create_digital_twin_audit_event(
        sequence_number=1,
        event_type="merge",
        snapshot_id=uuid4(),
        occurred_at=timestamp,
        previous_hash=GENESIS_HASH,
    )
    chain = create_digital_twin_audit_chain((first,))

    chain = append_digital_twin_audit_event(
        chain,
        event_type="recovery",
        snapshot_id=uuid4(),
        occurred_at=timestamp + timedelta(seconds=1),
    )
    return append_digital_twin_audit_event(
        chain,
        event_type="compensation",
        snapshot_id=first.snapshot_id,
        occurred_at=timestamp + timedelta(seconds=2),
    )


def test_query_returns_all_events_without_filters():
    chain = _chain()

    assert query_digital_twin_audit_events(chain) == chain.events


def test_query_filters_by_event_type():
    chain = _chain()

    results = query_digital_twin_audit_events(
        chain,
        DigitalTwinAuditQuery(event_type="recovery"),
    )

    assert len(results) == 1
    assert results[0].event_type == "recovery"


def test_query_filters_by_snapshot_id():
    chain = _chain()
    snapshot_id = chain.events[0].snapshot_id

    results = query_digital_twin_audit_events(
        chain,
        DigitalTwinAuditQuery(snapshot_id=snapshot_id),
    )

    assert len(results) == 2
    assert all(event.snapshot_id == snapshot_id for event in results)


def test_query_filters_by_inclusive_sequence_range():
    chain = _chain()

    results = query_digital_twin_audit_events(
        chain,
        DigitalTwinAuditQuery(
            min_sequence_number=2,
            max_sequence_number=3,
        ),
    )

    assert [event.sequence_number for event in results] == [2, 3]


def test_query_filters_by_inclusive_timestamp_range():
    chain = _chain()

    results = query_digital_twin_audit_events(
        chain,
        DigitalTwinAuditQuery(
            occurred_after=datetime(2026, 1, 1, 0, 0, 1, tzinfo=UTC),
            occurred_before=datetime(2026, 1, 1, 0, 0, 2, tzinfo=UTC),
        ),
    )

    assert [event.sequence_number for event in results] == [2, 3]


def test_query_combines_filters():
    chain = _chain()

    results = query_digital_twin_audit_events(
        chain,
        DigitalTwinAuditQuery(
            event_type="compensation",
            min_sequence_number=2,
        ),
    )

    assert len(results) == 1
    assert results[0].sequence_number == 3


def test_query_returns_empty_tuple_when_no_event_matches():
    chain = _chain()

    results = query_digital_twin_audit_events(
        chain,
        DigitalTwinAuditQuery(event_type="recovery", min_sequence_number=3),
    )

    assert results == ()


def test_query_rejects_invalid_chain():
    with pytest.raises(TypeError, match="DigitalTwinAuditChain"):
        query_digital_twin_audit_events(None)


def test_query_rejects_invalid_query_type():
    with pytest.raises(TypeError, match="DigitalTwinAuditQuery"):
        query_digital_twin_audit_events(_chain(), {})


def test_query_rejects_reversed_sequence_range():
    with pytest.raises(ValidationError, match="Minimum sequence"):
        DigitalTwinAuditQuery(
            min_sequence_number=3,
            max_sequence_number=1,
        )


def test_query_rejects_naive_timestamp():
    with pytest.raises(ValidationError, match="timezone-aware"):
        DigitalTwinAuditQuery(
            occurred_after=datetime(2026, 1, 1),
        )


def test_query_rejects_reversed_timestamp_range():
    with pytest.raises(ValidationError, match="cannot exceed"):
        DigitalTwinAuditQuery(
            occurred_after=datetime(2026, 1, 2, tzinfo=UTC),
            occurred_before=datetime(2026, 1, 1, tzinfo=UTC),
        )


def test_query_model_is_immutable():
    query = DigitalTwinAuditQuery(event_type="merge")

    with pytest.raises(ValidationError):
        query.event_type = "recovery"


def test_compliance_report_counts_all_lifecycle_events():
    report = generate_digital_twin_audit_compliance_report(_chain())

    assert report.event_count == 3
    assert report.merge_event_count == 1
    assert report.recovery_event_count == 1
    assert report.compensation_event_count == 1
    assert report.chain_integrity_valid
    assert report.compliance_passed
    assert report.missing_event_types == ()


def test_compliance_report_records_sequence_boundaries():
    report = generate_digital_twin_audit_compliance_report(_chain())

    assert report.first_sequence_number == 1
    assert report.last_sequence_number == 3


def test_compliance_report_records_unique_snapshot_ids():
    chain = _chain()
    report = generate_digital_twin_audit_compliance_report(chain)

    assert len(report.snapshot_ids) == 2


def test_compliance_report_detects_missing_required_event_types():
    chain = create_digital_twin_audit_chain(
        (
            create_digital_twin_audit_event(
                sequence_number=1,
                event_type="merge",
                snapshot_id=uuid4(),
                occurred_at=datetime(2026, 1, 1, tzinfo=UTC),
            ),
        )
    )

    report = generate_digital_twin_audit_compliance_report(chain)

    assert report.chain_integrity_valid
    assert not report.compliance_passed
    assert report.missing_event_types == ("recovery", "compensation")
    assert len(report.findings) == 2


def test_compliance_report_supports_custom_required_event_types():
    report = generate_digital_twin_audit_compliance_report(
        _chain(),
        required_event_types=("merge",),
    )

    assert report.compliance_passed
    assert report.required_event_types == ("merge",)
    assert report.missing_event_types == ()


def test_compliance_report_rejects_duplicate_required_types():
    with pytest.raises(ValueError, match="unique"):
        generate_digital_twin_audit_compliance_report(
            _chain(),
            required_event_types=("merge", "merge"),
        )


def test_compliance_report_rejects_unsupported_required_types():
    with pytest.raises(ValueError, match="unsupported"):
        generate_digital_twin_audit_compliance_report(
            _chain(),
            required_event_types=("delete",),
        )


def test_compliance_report_rejects_invalid_chain_type():
    with pytest.raises(TypeError, match="DigitalTwinAuditChain"):
        generate_digital_twin_audit_compliance_report(None)


def test_compliance_report_detects_tampered_chain():
    chain = _chain()
    tampered_event = chain.events[0].model_copy(update={"event_hash": "f" * 64})
    tampered_chain = chain.model_copy(update={"events": (tampered_event, *chain.events[1:])})

    report = generate_digital_twin_audit_compliance_report(tampered_chain)

    assert not report.chain_integrity_valid
    assert not report.compliance_passed
    assert "Audit chain integrity verification failed." in report.findings


def test_all_supported_event_types_are_explicit():
    assert ALL_AUDIT_EVENT_TYPES == ("merge", "recovery", "compensation")


def test_compliance_report_model_is_immutable():
    report = generate_digital_twin_audit_compliance_report(_chain())

    with pytest.raises(ValidationError):
        report.event_count = 99
