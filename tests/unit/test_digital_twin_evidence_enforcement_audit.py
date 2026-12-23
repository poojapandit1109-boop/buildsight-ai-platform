from datetime import UTC, datetime
from uuid import UUID

import pytest
from pydantic import ValidationError

from buildsight.digital_twin.audit_chain import (
    GENESIS_HASH,
    DigitalTwinAuditEvent,
    create_digital_twin_audit_chain,
    create_digital_twin_audit_event,
    verify_digital_twin_audit_chain,
)
from buildsight.digital_twin.evidence_enforcement import (
    DigitalTwinEvidenceEnforcementPolicy,
    DigitalTwinEvidenceEnforcementResult,
    EvidenceEnforcementDecision,
    EvidenceEnforcementReasonCode,
)
from buildsight.digital_twin.evidence_export import (
    export_digital_twin_audit_evidence,
    verify_digital_twin_audit_evidence,
)
from buildsight.digital_twin.evidence_import import import_digital_twin_audit_evidence
from buildsight.digital_twin.lifecycle_audit import (
    append_evidence_enforcement_audit_event,
)

TIMESTAMP = datetime(2026, 12, 23, 12, 0, tzinfo=UTC)
SNAPSHOT_ID = UUID("00000000-0000-4000-8000-000000000073")
EVENT_ID = UUID("00000000-0000-4000-8000-000000000074")
MANIFEST_DIGEST = "a" * 64


def _base_chain():
    event = create_digital_twin_audit_event(
        event_id=UUID("00000000-0000-4000-8000-000000000071"),
        sequence_number=1,
        event_type="merge",
        snapshot_id=SNAPSHOT_ID,
        occurred_at=TIMESTAMP,
    )
    return create_digital_twin_audit_chain((event,))


def _result(
    decision=EvidenceEnforcementDecision.ALLOW,
    reason=EvidenceEnforcementReasonCode.VALIDATED_EVIDENCE,
    *,
    review=False,
):
    return DigitalTwinEvidenceEnforcementResult(
        decision=decision,
        reason_code=reason,
        schema_version="1.0",
        manifest_digest=MANIFEST_DIGEST,
        event_count=3,
        issue_codes=(),
        human_review_required=review,
        policy=DigitalTwinEvidenceEnforcementPolicy(
            require_human_review=review,
        ),
    )


def _append(result=None):
    return append_evidence_enforcement_audit_event(
        _base_chain(),
        result or _result(),
        snapshot_id=SNAPSHOT_ID,
        occurred_at=TIMESTAMP,
        event_id=EVENT_ID,
    )


def test_enforcement_event_is_appended_and_chain_is_valid():
    original = _base_chain()
    updated = append_evidence_enforcement_audit_event(
        original,
        _result(),
        snapshot_id=SNAPSHOT_ID,
        occurred_at=TIMESTAMP,
        event_id=EVENT_ID,
    )
    event = updated.events[-1]

    assert len(original.events) == 1
    assert len(updated.events) == 2
    assert event.event_type == "evidence_enforcement"
    assert event.enforcement_decision == "allow"
    assert event.enforcement_reason_code == "validated_evidence"
    assert event.evidence_schema_version == "1.0"
    assert event.manifest_digest == MANIFEST_DIGEST
    assert event.evidence_event_count == 3
    assert event.issue_codes == ()
    assert event.human_review_required is False
    assert event.require_human_review is False
    assert verify_digital_twin_audit_chain(updated)


def test_enforcement_event_captures_human_review_policy():
    chain = _append(
        _result(
            EvidenceEnforcementDecision.REQUIRE_HUMAN_REVIEW,
            EvidenceEnforcementReasonCode.HUMAN_REVIEW_REQUIRED,
            review=True,
        )
    )
    event = chain.events[-1]

    assert event.enforcement_decision == "require_human_review"
    assert event.human_review_required
    assert event.require_human_review


def test_enforcement_event_captures_block_decision():
    chain = _append(
        _result(
            EvidenceEnforcementDecision.BLOCK,
            EvidenceEnforcementReasonCode.INTEGRITY_FAILURE,
        )
    )

    assert chain.events[-1].enforcement_decision == "block"
    assert chain.events[-1].enforcement_reason_code == "integrity_failure"


def test_enforcement_event_hash_is_deterministic():
    assert _append().events[-1].event_hash == _append().events[-1].event_hash


def test_enforcement_metadata_is_covered_by_event_hash():
    event = _append().events[-1]
    changed = event.model_copy(update={"enforcement_decision": "block"})

    with pytest.raises(ValidationError, match="hash"):
        DigitalTwinAuditEvent.model_validate(changed.model_dump())


def test_enforcement_metadata_is_required():
    with pytest.raises(ValueError, match="complete decision metadata"):
        create_digital_twin_audit_event(
            sequence_number=1,
            event_type="evidence_enforcement",
            snapshot_id=SNAPSHOT_ID,
            occurred_at=TIMESTAMP,
        )


def test_lifecycle_event_rejects_enforcement_metadata():
    with pytest.raises(ValueError, match="only valid"):
        create_digital_twin_audit_event(
            sequence_number=1,
            event_type="merge",
            snapshot_id=SNAPSHOT_ID,
            occurred_at=TIMESTAMP,
            enforcement_decision="allow",
        )


def test_legacy_lifecycle_hash_remains_unchanged():
    payload = {
        "event_id": "00000000-0000-4000-8000-000000000071",
        "sequence_number": 1,
        "event_type": "merge",
        "snapshot_id": "00000000-0000-4000-8000-000000000073",
        "related_snapshot_ids": [],
        "occurred_at": "2026-12-23T12:00:00+00:00",
        "previous_hash": GENESIS_HASH,
    }
    expected = (
        __import__("hashlib")
        .sha256(
            __import__("json")
            .dumps(
                payload,
                sort_keys=True,
                separators=(",", ":"),
                ensure_ascii=True,
            )
            .encode("utf-8")
        )
        .hexdigest()
    )

    event = create_digital_twin_audit_event(
        event_id=UUID("00000000-0000-4000-8000-000000000071"),
        sequence_number=1,
        event_type="merge",
        snapshot_id=SNAPSHOT_ID,
        occurred_at=TIMESTAMP,
        previous_hash=GENESIS_HASH,
    )

    assert event.event_hash == expected


def test_export_import_preserve_enforcement_event():
    package = export_digital_twin_audit_evidence(_append())

    assert verify_digital_twin_audit_evidence(package)

    imported = import_digital_twin_audit_evidence(package.to_json())

    assert imported.valid
    assert imported.package is not None
    assert imported.package.events[-1].enforcement_decision == "allow"
    assert imported.package.events[-1].manifest_digest == MANIFEST_DIGEST


def test_export_detects_tampered_enforcement_metadata():
    package = export_digital_twin_audit_evidence(_append())
    changed_event = package.events[-1].model_copy(update={"enforcement_decision": "block"})
    changed_package = package.model_copy(update={"events": (*package.events[:-1], changed_event)})

    with pytest.raises(ValueError, match="manifest digest"):
        verify_digital_twin_audit_evidence(changed_package)


def test_enforcement_audit_rejects_invalid_arguments():
    with pytest.raises(TypeError, match="DigitalTwinAuditChain"):
        append_evidence_enforcement_audit_event(None, _result(), snapshot_id=SNAPSHOT_ID)

    with pytest.raises(TypeError, match="DigitalTwinEvidenceEnforcementResult"):
        append_evidence_enforcement_audit_event(_base_chain(), None, snapshot_id=SNAPSHOT_ID)


def test_enforcement_audit_rejects_missing_identity_metadata():
    result = _result().model_copy(update={"manifest_digest": None})

    with pytest.raises(ValueError, match="identity metadata"):
        append_evidence_enforcement_audit_event(_base_chain(), result, snapshot_id=SNAPSHOT_ID)


def test_enforcement_event_is_queryable():
    from buildsight.digital_twin.audit_reporting import (
        DigitalTwinAuditQuery,
        query_digital_twin_audit_events,
    )

    chain = _append()
    results = query_digital_twin_audit_events(
        chain,
        DigitalTwinAuditQuery(event_type="evidence_enforcement"),
    )

    assert len(results) == 1
    assert results[0] == chain.events[-1]


def test_compliance_report_counts_enforcement_separately():
    from buildsight.digital_twin.audit_reporting import (
        generate_digital_twin_audit_compliance_report,
    )

    report = generate_digital_twin_audit_compliance_report(_append())

    assert report.event_count == 2
    assert report.merge_event_count == 1
    assert report.enforcement_event_count == 1
    assert report.recovery_event_count == 0
    assert report.compensation_event_count == 0
    assert report.chain_integrity_valid
    assert not report.compliance_passed
    assert report.missing_event_types == ("recovery", "compensation")


def test_invalid_enforcement_digest_is_rejected():
    with pytest.raises(ValueError, match="SHA-256"):
        from buildsight.digital_twin.audit_chain import create_digital_twin_audit_event

        create_digital_twin_audit_event(
            sequence_number=1,
            event_type="evidence_enforcement",
            snapshot_id=SNAPSHOT_ID,
            occurred_at=TIMESTAMP,
            enforcement_decision="allow",
            enforcement_reason_code="validated_evidence",
            evidence_schema_version="1.0",
            manifest_digest="invalid",
            evidence_event_count=3,
            issue_codes=(),
            human_review_required=False,
            require_human_review=False,
        )
