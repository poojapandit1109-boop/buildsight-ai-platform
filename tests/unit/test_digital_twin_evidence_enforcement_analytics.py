from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest
from pydantic import ValidationError

from buildsight.digital_twin import (
    DigitalTwinEvidenceEnforcementAnalyticsQuery,
    DigitalTwinEvidenceEnforcementAnalyticsReport,
    analyze_digital_twin_evidence_enforcement,
)
from buildsight.digital_twin.audit_chain import (
    GENESIS_HASH,
    create_digital_twin_audit_chain,
    create_digital_twin_audit_event,
)
from buildsight.digital_twin.evidence_enforcement import (
    EvidenceEnforcementDecision,
    EvidenceEnforcementReasonCode,
)

TIMESTAMP = datetime(2026, 12, 23, 12, 0, tzinfo=UTC)
SNAPSHOT_A = UUID("00000000-0000-4000-8000-000000000074")
SNAPSHOT_B = UUID("00000000-0000-4000-8000-000000000075")


def _event(
    sequence,
    *,
    decision,
    reason,
    snapshot_id=SNAPSHOT_A,
    issue_codes=(),
    human_review_required=False,
    require_human_review=False,
):
    previous_hash = GENESIS_HASH if sequence == 1 else None

    return {
        "sequence": sequence,
        "decision": decision,
        "reason": reason,
        "snapshot_id": snapshot_id,
        "issue_codes": issue_codes,
        "human_review_required": human_review_required,
        "require_human_review": require_human_review,
        "previous_hash": previous_hash,
    }


def _chain():
    specifications = (
        _event(
            1,
            decision="allow",
            reason="validated_evidence",
        ),
        _event(
            2,
            decision="require_human_review",
            reason="human_review_required",
            snapshot_id=SNAPSHOT_B,
            human_review_required=True,
            require_human_review=True,
        ),
        _event(
            3,
            decision="block",
            reason="integrity_failure",
            issue_codes=("manifest_mismatch", "invalid_event_hash"),
        ),
        _event(
            4,
            decision="block",
            reason="integrity_failure",
            issue_codes=("manifest_mismatch",),
            require_human_review=True,
        ),
        _event(
            5,
            decision="allow",
            reason="validated_evidence",
            snapshot_id=SNAPSHOT_B,
        ),
    )

    events = []
    previous_hash = GENESIS_HASH

    for specification in specifications:
        event = create_digital_twin_audit_event(
            sequence_number=specification["sequence"],
            event_type="evidence_enforcement",
            snapshot_id=specification["snapshot_id"],
            occurred_at=TIMESTAMP + timedelta(seconds=specification["sequence"] - 1),
            previous_hash=previous_hash,
            enforcement_decision=specification["decision"],
            enforcement_reason_code=specification["reason"],
            evidence_schema_version="1.0",
            manifest_digest="a" * 64,
            evidence_event_count=3,
            issue_codes=specification["issue_codes"],
            human_review_required=specification["human_review_required"],
            require_human_review=specification["require_human_review"],
        )
        events.append(event)
        previous_hash = event.event_hash

    return create_digital_twin_audit_chain(tuple(events))


def test_analytics_counts_all_enforcement_decisions():
    report = analyze_digital_twin_evidence_enforcement(_chain())

    assert isinstance(report, DigitalTwinEvidenceEnforcementAnalyticsReport)
    assert report.total_event_count == 5
    assert {item.decision: item.count for item in report.decision_counts} == {
        EvidenceEnforcementDecision.ALLOW: 2,
        EvidenceEnforcementDecision.REQUIRE_HUMAN_REVIEW: 1,
        EvidenceEnforcementDecision.BLOCK: 2,
    }


def test_analytics_counts_reason_codes():
    report = analyze_digital_twin_evidence_enforcement(_chain())

    assert {item.reason_code: item.count for item in report.reason_code_counts} == {
        EvidenceEnforcementReasonCode.VALIDATED_EVIDENCE: 2,
        EvidenceEnforcementReasonCode.HUMAN_REVIEW_REQUIRED: 1,
        EvidenceEnforcementReasonCode.INTEGRITY_FAILURE: 2,
    }


def test_analytics_counts_issue_codes_deterministically():
    report = analyze_digital_twin_evidence_enforcement(_chain())

    assert [(item.issue_code, item.count) for item in report.issue_code_counts] == [
        ("invalid_event_hash", 1),
        ("manifest_mismatch", 2),
    ]


def test_analytics_separates_review_outcome_from_policy():
    report = analyze_digital_twin_evidence_enforcement(_chain())

    assert report.human_review_required_count == 1
    assert report.policy_review_required_count == 2


def test_analytics_counts_blocked_events():
    report = analyze_digital_twin_evidence_enforcement(_chain())

    assert report.blocked_event_count == 2


def test_analytics_records_sequence_boundaries_and_snapshots():
    report = analyze_digital_twin_evidence_enforcement(_chain())

    assert report.first_sequence_number == 1
    assert report.last_sequence_number == 5
    assert report.snapshot_ids == (SNAPSHOT_A, SNAPSHOT_B)


def test_analytics_filters_by_decision():
    report = analyze_digital_twin_evidence_enforcement(
        _chain(),
        DigitalTwinEvidenceEnforcementAnalyticsQuery(
            decisions=(EvidenceEnforcementDecision.BLOCK,)
        ),
    )

    assert report.total_event_count == 2
    assert report.blocked_event_count == 2


def test_analytics_filters_by_reason_code():
    report = analyze_digital_twin_evidence_enforcement(
        _chain(),
        DigitalTwinEvidenceEnforcementAnalyticsQuery(
            reason_codes=(EvidenceEnforcementReasonCode.INTEGRITY_FAILURE,)
        ),
    )

    assert report.total_event_count == 2
    assert report.issue_code_counts[0].issue_code == "invalid_event_hash"


def test_analytics_filters_by_snapshot_ids():
    report = analyze_digital_twin_evidence_enforcement(
        _chain(),
        DigitalTwinEvidenceEnforcementAnalyticsQuery(snapshot_ids=(SNAPSHOT_B,)),
    )

    assert report.total_event_count == 2
    assert report.snapshot_ids == (SNAPSHOT_B,)


def test_analytics_filters_by_inclusive_sequence_range():
    report = analyze_digital_twin_evidence_enforcement(
        _chain(),
        DigitalTwinEvidenceEnforcementAnalyticsQuery(
            min_sequence_number=2,
            max_sequence_number=4,
        ),
    )

    assert report.total_event_count == 3
    assert report.first_sequence_number == 2
    assert report.last_sequence_number == 4


def test_analytics_filters_by_inclusive_timestamp_range():
    report = analyze_digital_twin_evidence_enforcement(
        _chain(),
        DigitalTwinEvidenceEnforcementAnalyticsQuery(
            occurred_after=TIMESTAMP + timedelta(seconds=1),
            occurred_before=TIMESTAMP + timedelta(seconds=3),
        ),
    )

    assert report.total_event_count == 3
    assert report.first_sequence_number == 2
    assert report.last_sequence_number == 4


def test_analytics_combines_multiple_filters():
    report = analyze_digital_twin_evidence_enforcement(
        _chain(),
        DigitalTwinEvidenceEnforcementAnalyticsQuery(
            decisions=(EvidenceEnforcementDecision.BLOCK,),
            reason_codes=(EvidenceEnforcementReasonCode.INTEGRITY_FAILURE,),
            min_sequence_number=3,
        ),
    )

    assert report.total_event_count == 2
    assert report.blocked_event_count == 2


def test_analytics_returns_empty_report_when_nothing_matches():
    report = analyze_digital_twin_evidence_enforcement(
        _chain(),
        DigitalTwinEvidenceEnforcementAnalyticsQuery(
            decisions=(EvidenceEnforcementDecision.REQUIRE_HUMAN_REVIEW,),
            min_sequence_number=5,
        ),
    )

    assert report.total_event_count == 0
    assert report.blocked_event_count == 0
    assert report.human_review_required_count == 0
    assert report.policy_review_required_count == 0
    assert report.decision_counts == ()
    assert report.reason_code_counts == ()
    assert report.issue_code_counts == ()
    assert report.first_sequence_number is None
    assert report.last_sequence_number is None
    assert report.snapshot_ids == ()


def test_analytics_is_deterministic():
    chain = _chain()

    first = analyze_digital_twin_evidence_enforcement(chain)
    second = analyze_digital_twin_evidence_enforcement(chain)

    assert first.model_dump(mode="json") == second.model_dump(mode="json")


def test_analytics_does_not_mutate_original_chain():
    chain = _chain()
    original = chain.model_dump(mode="json")

    analyze_digital_twin_evidence_enforcement(chain)

    assert chain.model_dump(mode="json") == original


def test_analytics_rejects_invalid_chain_type():
    with pytest.raises(TypeError, match="DigitalTwinAuditChain"):
        analyze_digital_twin_evidence_enforcement(None)


def test_analytics_rejects_invalid_query_type():
    with pytest.raises(TypeError, match="AnalyticsQuery"):
        analyze_digital_twin_evidence_enforcement(_chain(), {})


def test_query_rejects_duplicate_decisions():
    with pytest.raises(ValidationError):
        DigitalTwinEvidenceEnforcementAnalyticsQuery(
            decisions=(
                EvidenceEnforcementDecision.BLOCK,
                EvidenceEnforcementDecision.BLOCK,
            )
        )


def test_query_rejects_duplicate_snapshot_ids():
    with pytest.raises(ValidationError):
        DigitalTwinEvidenceEnforcementAnalyticsQuery(snapshot_ids=(SNAPSHOT_A, SNAPSHOT_A))


def test_query_rejects_reversed_sequence_range():
    with pytest.raises(ValidationError):
        DigitalTwinEvidenceEnforcementAnalyticsQuery(
            min_sequence_number=5,
            max_sequence_number=2,
        )


def test_query_rejects_naive_timestamp():
    with pytest.raises(ValidationError, match="timezone-aware"):
        DigitalTwinEvidenceEnforcementAnalyticsQuery(occurred_after=datetime(2026, 12, 23, 12, 0))


def test_query_rejects_reversed_timestamp_range():
    with pytest.raises(ValidationError, match="cannot exceed"):
        DigitalTwinEvidenceEnforcementAnalyticsQuery(
            occurred_after=TIMESTAMP + timedelta(days=1),
            occurred_before=TIMESTAMP,
        )


def test_query_model_is_immutable():
    query = DigitalTwinEvidenceEnforcementAnalyticsQuery()

    with pytest.raises(ValidationError):
        query.min_sequence_number = 10


def test_analytics_report_is_immutable():
    report = analyze_digital_twin_evidence_enforcement(_chain())

    with pytest.raises(ValidationError):
        report.total_event_count = 100


def test_analytics_rejects_chain_with_non_enforcement_events():
    from buildsight.digital_twin.audit_chain import (
        append_digital_twin_audit_event,
    )

    chain = append_digital_twin_audit_event(
        _chain(),
        event_type="merge",
        snapshot_id=SNAPSHOT_A,
        occurred_at=TIMESTAMP + timedelta(seconds=5),
    )

    report = analyze_digital_twin_evidence_enforcement(chain)

    assert report.total_event_count == 5
