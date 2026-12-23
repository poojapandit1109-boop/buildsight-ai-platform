"""Tests for deterministic evidence enforcement dashboard projections."""

import pytest
from pydantic import ValidationError

from buildsight.digital_twin.evidence_enforcement import (
    EvidenceEnforcementDecision,
    EvidenceEnforcementReasonCode,
)
from buildsight.digital_twin.evidence_enforcement_analytics import (
    DigitalTwinEvidenceDecisionCount,
    DigitalTwinEvidenceEnforcementAnalyticsReport,
    DigitalTwinEvidenceIssueCount,
    DigitalTwinEvidenceReasonCount,
)
from buildsight.digital_twin.evidence_enforcement_dashboard import (
    DigitalTwinEvidenceEnforcementDashboard,
    build_digital_twin_evidence_enforcement_dashboard,
)


def _report() -> DigitalTwinEvidenceEnforcementAnalyticsReport:
    return DigitalTwinEvidenceEnforcementAnalyticsReport(
        total_event_count=5,
        decision_counts=(
            DigitalTwinEvidenceDecisionCount(
                decision=EvidenceEnforcementDecision.ALLOW,
                count=2,
            ),
            DigitalTwinEvidenceDecisionCount(
                decision=EvidenceEnforcementDecision.REQUIRE_HUMAN_REVIEW,
                count=1,
            ),
            DigitalTwinEvidenceDecisionCount(
                decision=EvidenceEnforcementDecision.BLOCK,
                count=2,
            ),
        ),
        reason_code_counts=(
            DigitalTwinEvidenceReasonCount(
                reason_code=EvidenceEnforcementReasonCode.VALIDATED_EVIDENCE,
                count=2,
            ),
            DigitalTwinEvidenceReasonCount(
                reason_code=EvidenceEnforcementReasonCode.HUMAN_REVIEW_REQUIRED,
                count=1,
            ),
            DigitalTwinEvidenceReasonCount(
                reason_code=EvidenceEnforcementReasonCode.INTEGRITY_FAILURE,
                count=2,
            ),
        ),
        issue_code_counts=(
            DigitalTwinEvidenceIssueCount(
                issue_code="invalid_event_hash",
                count=1,
            ),
            DigitalTwinEvidenceIssueCount(
                issue_code="manifest_mismatch",
                count=2,
            ),
        ),
        human_review_required_count=1,
        policy_review_required_count=2,
        blocked_event_count=2,
        first_sequence_number=1,
        last_sequence_number=5,
    )


def _empty_report() -> DigitalTwinEvidenceEnforcementAnalyticsReport:
    return DigitalTwinEvidenceEnforcementAnalyticsReport(
        total_event_count=0,
        decision_counts=(),
        reason_code_counts=(),
        issue_code_counts=(),
        human_review_required_count=0,
        policy_review_required_count=0,
        blocked_event_count=0,
        first_sequence_number=None,
        last_sequence_number=None,
        snapshot_ids=(),
    )


def test_dashboard_projects_total_event_count():
    dashboard = build_digital_twin_evidence_enforcement_dashboard(_report())

    assert dashboard.total_event_count == 5
    assert dashboard.has_events is True


def test_dashboard_projects_decision_counts():
    dashboard = build_digital_twin_evidence_enforcement_dashboard(_report())

    assert dashboard.allowed_event_count == 2
    assert dashboard.human_review_event_count == 1
    assert dashboard.blocked_event_count == 2


def test_dashboard_projects_decision_percentages():
    dashboard = build_digital_twin_evidence_enforcement_dashboard(_report())

    assert dashboard.allowed_percentage == 40.0
    assert dashboard.human_review_percentage == 20.0
    assert dashboard.blocked_percentage == 40.0


def test_dashboard_decision_metrics_include_every_decision():
    dashboard = build_digital_twin_evidence_enforcement_dashboard(_report())

    assert tuple(item.decision for item in dashboard.decision_metrics) == tuple(
        EvidenceEnforcementDecision
    )


def test_dashboard_reason_metrics_include_every_reason():
    dashboard = build_digital_twin_evidence_enforcement_dashboard(_report())

    assert tuple(item.reason_code for item in dashboard.reason_metrics) == tuple(
        EvidenceEnforcementReasonCode
    )


def test_dashboard_decision_metrics_preserve_counts():
    dashboard = build_digital_twin_evidence_enforcement_dashboard(_report())

    counts = {item.decision: item.count for item in dashboard.decision_metrics}

    assert counts[EvidenceEnforcementDecision.ALLOW] == 2
    assert counts[EvidenceEnforcementDecision.REQUIRE_HUMAN_REVIEW] == 1
    assert counts[EvidenceEnforcementDecision.BLOCK] == 2


def test_dashboard_reason_metrics_preserve_counts():
    dashboard = build_digital_twin_evidence_enforcement_dashboard(_report())

    counts = {item.reason_code: item.count for item in dashboard.reason_metrics}

    assert counts[EvidenceEnforcementReasonCode.VALIDATED_EVIDENCE] == 2
    assert counts[EvidenceEnforcementReasonCode.HUMAN_REVIEW_REQUIRED] == 1
    assert counts[EvidenceEnforcementReasonCode.INTEGRITY_FAILURE] == 2


def test_dashboard_projects_issue_metrics():
    dashboard = build_digital_twin_evidence_enforcement_dashboard(_report())

    assert [(item.issue_code, item.count) for item in dashboard.issue_metrics] == [
        ("invalid_event_hash", 1),
        ("manifest_mismatch", 2),
    ]


def test_dashboard_issue_percentages_use_total_event_count():
    dashboard = build_digital_twin_evidence_enforcement_dashboard(_report())

    percentages = {item.issue_code: item.percentage for item in dashboard.issue_metrics}

    assert percentages == {
        "invalid_event_hash": 20.0,
        "manifest_mismatch": 40.0,
    }


def test_dashboard_projects_review_counts():
    dashboard = build_digital_twin_evidence_enforcement_dashboard(_report())

    assert dashboard.human_review_required_count == 1
    assert dashboard.policy_review_required_count == 2


def test_dashboard_projects_sequence_boundaries():
    dashboard = build_digital_twin_evidence_enforcement_dashboard(_report())

    assert dashboard.first_sequence_number == 1
    assert dashboard.last_sequence_number == 5


def test_dashboard_projects_unique_snapshot_count():
    dashboard = build_digital_twin_evidence_enforcement_dashboard(_report())

    assert dashboard.unique_snapshot_count == 0


def test_dashboard_supports_empty_report():
    dashboard = build_digital_twin_evidence_enforcement_dashboard(_empty_report())

    assert dashboard.total_event_count == 0
    assert dashboard.has_events is False
    assert dashboard.allowed_percentage == 0.0
    assert dashboard.human_review_percentage == 0.0
    assert dashboard.blocked_percentage == 0.0


def test_empty_dashboard_includes_zero_count_decision_metrics():
    dashboard = build_digital_twin_evidence_enforcement_dashboard(_empty_report())

    assert len(dashboard.decision_metrics) == len(EvidenceEnforcementDecision)
    assert all(item.count == 0 for item in dashboard.decision_metrics)
    assert all(item.percentage == 0.0 for item in dashboard.decision_metrics)


def test_empty_dashboard_includes_zero_count_reason_metrics():
    dashboard = build_digital_twin_evidence_enforcement_dashboard(_empty_report())

    assert len(dashboard.reason_metrics) == len(EvidenceEnforcementReasonCode)
    assert all(item.count == 0 for item in dashboard.reason_metrics)


def test_dashboard_is_deterministic():
    report = _report()

    first = build_digital_twin_evidence_enforcement_dashboard(report)
    second = build_digital_twin_evidence_enforcement_dashboard(report)

    assert first.model_dump(mode="json") == second.model_dump(mode="json")


def test_dashboard_does_not_mutate_source_report():
    report = _report()
    before = report.model_dump(mode="json")

    build_digital_twin_evidence_enforcement_dashboard(report)

    assert report.model_dump(mode="json") == before


def test_dashboard_is_immutable():
    dashboard = build_digital_twin_evidence_enforcement_dashboard(_report())

    with pytest.raises(ValidationError):
        dashboard.total_event_count = 99


def test_dashboard_rejects_extra_fields():
    with pytest.raises(ValueError):
        DigitalTwinEvidenceEnforcementDashboard(
            total_event_count=0,
            allowed_event_count=0,
            human_review_event_count=0,
            blocked_event_count=0,
            human_review_required_count=0,
            policy_review_required_count=0,
            allowed_percentage=0.0,
            human_review_percentage=0.0,
            blocked_percentage=0.0,
            unique_snapshot_count=0,
            unexpected_field=True,
        )


def test_builder_rejects_invalid_report_type():
    with pytest.raises(TypeError, match="DigitalTwinEvidenceEnforcementAnalyticsReport"):
        build_digital_twin_evidence_enforcement_dashboard({})


def test_dashboard_serializes_to_json_compatible_data():
    dashboard = build_digital_twin_evidence_enforcement_dashboard(_report())

    payload = dashboard.model_dump(mode="json")

    assert payload["total_event_count"] == 5
    assert payload["allowed_percentage"] == 40.0
    assert isinstance(payload["decision_metrics"], list)


def test_dashboard_metric_rejects_percentage_above_one_hundred():
    from buildsight.digital_twin.evidence_enforcement_dashboard import (
        DigitalTwinEvidenceDashboardDecisionMetric,
    )

    with pytest.raises(ValueError):
        DigitalTwinEvidenceDashboardDecisionMetric(
            decision=EvidenceEnforcementDecision.ALLOW,
            count=1,
            percentage=101.0,
        )


def test_dashboard_metric_rejects_negative_count():
    from buildsight.digital_twin.evidence_enforcement_dashboard import (
        DigitalTwinEvidenceDashboardDecisionMetric,
    )

    with pytest.raises(ValueError):
        DigitalTwinEvidenceDashboardDecisionMetric(
            decision=EvidenceEnforcementDecision.ALLOW,
            count=-1,
            percentage=0.0,
        )
