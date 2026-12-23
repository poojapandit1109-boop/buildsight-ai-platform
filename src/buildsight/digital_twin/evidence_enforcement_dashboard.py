"""Deterministic dashboard projections for evidence enforcement analytics."""

from pydantic import BaseModel, ConfigDict, Field

from buildsight.digital_twin.evidence_enforcement import (
    EvidenceEnforcementDecision,
    EvidenceEnforcementReasonCode,
)
from buildsight.digital_twin.evidence_enforcement_analytics import (
    DigitalTwinEvidenceEnforcementAnalyticsReport,
)


class DigitalTwinEvidenceDashboardDecisionMetric(BaseModel):
    """Dashboard metric for one enforcement decision."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    decision: EvidenceEnforcementDecision
    count: int = Field(ge=0)
    percentage: float = Field(ge=0.0, le=100.0)


class DigitalTwinEvidenceDashboardReasonMetric(BaseModel):
    """Dashboard metric for one enforcement reason."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    reason_code: EvidenceEnforcementReasonCode
    count: int = Field(ge=0)
    percentage: float = Field(ge=0.0, le=100.0)


class DigitalTwinEvidenceDashboardIssueMetric(BaseModel):
    """Dashboard metric for one evidence integrity issue."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    issue_code: str = Field(min_length=1)
    count: int = Field(ge=1)
    percentage: float = Field(ge=0.0, le=100.0)


class DigitalTwinEvidenceEnforcementDashboard(BaseModel):
    """Immutable, presentation-ready evidence enforcement dashboard."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    total_event_count: int = Field(ge=0)

    allowed_event_count: int = Field(ge=0)
    human_review_event_count: int = Field(ge=0)
    blocked_event_count: int = Field(ge=0)

    human_review_required_count: int = Field(ge=0)
    policy_review_required_count: int = Field(ge=0)

    allowed_percentage: float = Field(ge=0.0, le=100.0)
    human_review_percentage: float = Field(ge=0.0, le=100.0)
    blocked_percentage: float = Field(ge=0.0, le=100.0)

    decision_metrics: tuple[DigitalTwinEvidenceDashboardDecisionMetric, ...] = ()
    reason_metrics: tuple[DigitalTwinEvidenceDashboardReasonMetric, ...] = ()
    issue_metrics: tuple[DigitalTwinEvidenceDashboardIssueMetric, ...] = ()

    first_sequence_number: int | None = Field(default=None, ge=1)
    last_sequence_number: int | None = Field(default=None, ge=1)
    unique_snapshot_count: int = Field(ge=0)

    @property
    def has_events(self) -> bool:
        """Whether the dashboard contains enforcement events."""
        return self.total_event_count > 0


def _percentage(count: int, total: int) -> float:
    """Calculate a stable percentage, including empty-report behavior."""
    if total == 0:
        return 0.0

    return round((count / total) * 100.0, 2)


def build_digital_twin_evidence_enforcement_dashboard(
    report: DigitalTwinEvidenceEnforcementAnalyticsReport,
) -> DigitalTwinEvidenceEnforcementDashboard:
    """Build a deterministic dashboard projection from a validated report."""
    if not isinstance(report, DigitalTwinEvidenceEnforcementAnalyticsReport):
        raise TypeError("report must be a DigitalTwinEvidenceEnforcementAnalyticsReport instance.")

    decision_lookup = {item.decision: item.count for item in report.decision_counts}

    reason_lookup = {item.reason_code: item.count for item in report.reason_code_counts}

    allowed_count = decision_lookup.get(EvidenceEnforcementDecision.ALLOW, 0)
    review_count = decision_lookup.get(
        EvidenceEnforcementDecision.REQUIRE_HUMAN_REVIEW,
        0,
    )
    blocked_count = decision_lookup.get(EvidenceEnforcementDecision.BLOCK, 0)

    total = report.total_event_count

    decision_metrics = tuple(
        DigitalTwinEvidenceDashboardDecisionMetric(
            decision=decision,
            count=count,
            percentage=_percentage(count, total),
        )
        for decision in EvidenceEnforcementDecision
        for count in (decision_lookup.get(decision, 0),)
    )

    reason_metrics = tuple(
        DigitalTwinEvidenceDashboardReasonMetric(
            reason_code=reason_code,
            count=count,
            percentage=_percentage(count, total),
        )
        for reason_code in EvidenceEnforcementReasonCode
        for count in (reason_lookup.get(reason_code, 0),)
    )

    issue_metrics = tuple(
        DigitalTwinEvidenceDashboardIssueMetric(
            issue_code=item.issue_code,
            count=item.count,
            percentage=_percentage(item.count, total),
        )
        for item in report.issue_code_counts
    )

    return DigitalTwinEvidenceEnforcementDashboard(
        total_event_count=total,
        allowed_event_count=allowed_count,
        human_review_event_count=review_count,
        blocked_event_count=blocked_count,
        human_review_required_count=report.human_review_required_count,
        policy_review_required_count=report.policy_review_required_count,
        allowed_percentage=_percentage(allowed_count, total),
        human_review_percentage=_percentage(review_count, total),
        blocked_percentage=_percentage(blocked_count, total),
        decision_metrics=decision_metrics,
        reason_metrics=reason_metrics,
        issue_metrics=issue_metrics,
        first_sequence_number=report.first_sequence_number,
        last_sequence_number=report.last_sequence_number,
        unique_snapshot_count=len(report.snapshot_ids),
    )
