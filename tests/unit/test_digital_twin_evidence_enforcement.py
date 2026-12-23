"""Tests for deterministic digital twin evidence enforcement."""

from uuid import UUID

import pytest

from buildsight.digital_twin import (
    DigitalTwinEvidenceEnforcementPolicy,
    DigitalTwinEvidenceIntegrityIssue,
    DigitalTwinEvidenceIntegrityReport,
    EvidenceEnforcementDecision,
    EvidenceEnforcementReasonCode,
    EvidenceIntegrityFailureCode,
    EvidenceIntegrityStatus,
    create_digital_twin_audit_chain,
    create_digital_twin_audit_event,
    enforce_digital_twin_evidence_integrity,
    export_digital_twin_audit_evidence,
    validate_digital_twin_evidence_integrity,
)


@pytest.fixture
def valid_report():
    event = create_digital_twin_audit_event(
        sequence_number=1,
        event_type="merge",
        snapshot_id=UUID("00000000-0000-4000-8000-000000000072"),
    )
    chain = create_digital_twin_audit_chain((event,))
    package = export_digital_twin_audit_evidence(chain)
    return validate_digital_twin_evidence_integrity(package)


@pytest.fixture
def invalid_report():
    return DigitalTwinEvidenceIntegrityReport(
        status=EvidenceIntegrityStatus.INVALID,
        schema_version="1.0",
        manifest_digest="a" * 64,
        event_count=1,
        issues=(
            DigitalTwinEvidenceIntegrityIssue(
                code=EvidenceIntegrityFailureCode.DIGEST_MISMATCH,
                message="Manifest digest mismatch.",
            ),
        ),
    )


def test_valid_evidence_is_allowed_by_default(valid_report):
    result = enforce_digital_twin_evidence_integrity(valid_report)

    assert result.decision == EvidenceEnforcementDecision.ALLOW
    assert result.reason_code == EvidenceEnforcementReasonCode.VALIDATED_EVIDENCE
    assert result.permitted
    assert not result.blocked
    assert not result.human_review_required


def test_valid_evidence_can_require_human_review(valid_report):
    policy = DigitalTwinEvidenceEnforcementPolicy(require_human_review=True)

    result = enforce_digital_twin_evidence_integrity(valid_report, policy)

    assert result.decision == EvidenceEnforcementDecision.REQUIRE_HUMAN_REVIEW
    assert result.reason_code == EvidenceEnforcementReasonCode.HUMAN_REVIEW_REQUIRED
    assert not result.permitted
    assert not result.blocked
    assert result.human_review_required


def test_invalid_evidence_is_always_blocked(invalid_report):
    result = enforce_digital_twin_evidence_integrity(invalid_report)

    assert result.decision == EvidenceEnforcementDecision.BLOCK
    assert result.reason_code == EvidenceEnforcementReasonCode.INTEGRITY_FAILURE
    assert result.blocked
    assert not result.permitted
    assert not result.human_review_required


def test_invalid_evidence_is_blocked_even_when_review_is_required(invalid_report):
    policy = DigitalTwinEvidenceEnforcementPolicy(require_human_review=True)

    result = enforce_digital_twin_evidence_integrity(invalid_report, policy)

    assert result.decision == EvidenceEnforcementDecision.BLOCK
    assert result.blocked


def test_result_preserves_audit_context(valid_report):
    result = enforce_digital_twin_evidence_integrity(valid_report)

    assert result.schema_version == valid_report.schema_version
    assert result.manifest_digest == valid_report.manifest_digest
    assert result.event_count == valid_report.event_count
    assert result.issue_codes == ()


def test_invalid_result_preserves_issue_codes(invalid_report):
    result = enforce_digital_twin_evidence_integrity(invalid_report)

    assert result.issue_codes == ("digest_mismatch",)


def test_enforcement_is_deterministic(valid_report):
    first = enforce_digital_twin_evidence_integrity(valid_report)
    second = enforce_digital_twin_evidence_integrity(valid_report)

    assert first == second


def test_enforcement_does_not_mutate_report(valid_report):
    before = valid_report.model_dump()
    enforce_digital_twin_evidence_integrity(valid_report)
    assert valid_report.model_dump() == before


def test_policy_is_frozen():
    policy = DigitalTwinEvidenceEnforcementPolicy()

    with pytest.raises(ValueError):
        policy.require_human_review = True


def test_result_is_frozen(valid_report):
    result = enforce_digital_twin_evidence_integrity(valid_report)

    with pytest.raises(ValueError):
        result.decision = EvidenceEnforcementDecision.BLOCK


def test_default_policy_is_recorded(valid_report):
    result = enforce_digital_twin_evidence_integrity(valid_report)

    assert result.policy == DigitalTwinEvidenceEnforcementPolicy()
    assert not result.policy.require_human_review


def test_invalid_report_type():
    with pytest.raises(TypeError):
        enforce_digital_twin_evidence_integrity(None)


def test_invalid_policy_type(valid_report):
    with pytest.raises(TypeError):
        enforce_digital_twin_evidence_integrity(valid_report, "invalid")
