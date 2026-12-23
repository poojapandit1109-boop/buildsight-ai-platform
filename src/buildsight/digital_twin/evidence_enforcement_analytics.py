"""Deterministic analytics for digital twin evidence enforcement audit events."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from buildsight.digital_twin.audit_chain import (
    DigitalTwinAuditChain,
    DigitalTwinAuditEvent,
    verify_digital_twin_audit_chain,
)
from buildsight.digital_twin.evidence_enforcement import (
    EvidenceEnforcementDecision,
    EvidenceEnforcementReasonCode,
)


class DigitalTwinEvidenceEnforcementAnalyticsQuery(BaseModel):
    """Immutable filters for evidence enforcement audit analytics."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    decisions: tuple[EvidenceEnforcementDecision, ...] | None = None
    reason_codes: tuple[EvidenceEnforcementReasonCode, ...] | None = None
    snapshot_ids: tuple[UUID, ...] | None = None
    min_sequence_number: int | None = Field(default=None, ge=1, strict=True)
    max_sequence_number: int | None = Field(default=None, ge=1, strict=True)
    occurred_after: datetime | None = None
    occurred_before: datetime | None = None

    @model_validator(mode="after")
    def validate_filters(self):
        if self.decisions is not None:
            if len(self.decisions) != len(set(self.decisions)):
                raise ValueError("decisions must contain unique values.")

        if self.reason_codes is not None:
            if len(self.reason_codes) != len(set(self.reason_codes)):
                raise ValueError("reason_codes must contain unique values.")

        if self.snapshot_ids is not None:
            if len(self.snapshot_ids) != len(set(self.snapshot_ids)):
                raise ValueError("snapshot_ids must contain unique values.")

        if (
            self.min_sequence_number is not None
            and self.max_sequence_number is not None
            and self.min_sequence_number > self.max_sequence_number
        ):
            raise ValueError("Minimum sequence number cannot exceed maximum.")

        for field_name in ("occurred_after", "occurred_before"):
            timestamp = getattr(self, field_name)
            if timestamp is not None:
                if timestamp.tzinfo is None or timestamp.utcoffset() is None:
                    raise ValueError(f"{field_name} must be timezone-aware.")

        if (
            self.occurred_after is not None
            and self.occurred_before is not None
            and self.occurred_after > self.occurred_before
        ):
            raise ValueError("occurred_after cannot exceed occurred_before.")

        return self


class DigitalTwinEvidenceDecisionCount(BaseModel):
    """Count for one enforcement decision."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    decision: EvidenceEnforcementDecision
    count: int = Field(ge=1)


class DigitalTwinEvidenceReasonCount(BaseModel):
    """Count for one enforcement reason code."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    reason_code: EvidenceEnforcementReasonCode
    count: int = Field(ge=1)


class DigitalTwinEvidenceIssueCount(BaseModel):
    """Count for one evidence integrity issue code."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    issue_code: str = Field(min_length=1)
    count: int = Field(ge=1)


class DigitalTwinEvidenceEnforcementAnalyticsReport(BaseModel):
    """Immutable, deterministic enforcement analytics report."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    total_event_count: int = Field(ge=0)
    decision_counts: tuple[DigitalTwinEvidenceDecisionCount, ...] = ()
    reason_code_counts: tuple[DigitalTwinEvidenceReasonCount, ...] = ()
    issue_code_counts: tuple[DigitalTwinEvidenceIssueCount, ...] = ()
    human_review_required_count: int = Field(ge=0)
    policy_review_required_count: int = Field(ge=0)
    blocked_event_count: int = Field(ge=0)
    first_sequence_number: int | None = Field(default=None, ge=1)
    last_sequence_number: int | None = Field(default=None, ge=1)
    snapshot_ids: tuple[UUID, ...] = ()

    @model_validator(mode="after")
    def validate_report_consistency(self):
        if self.total_event_count == 0:
            if (
                self.first_sequence_number is not None
                or self.last_sequence_number is not None
                or self.snapshot_ids
                or self.decision_counts
                or self.reason_code_counts
                or self.issue_code_counts
            ):
                raise ValueError("Empty analytics reports cannot contain event data.")

        elif (
            self.first_sequence_number is None
            or self.last_sequence_number is None
            or self.first_sequence_number > self.last_sequence_number
        ):
            raise ValueError("Non-empty reports require valid sequence boundaries.")

        if self.blocked_event_count > self.total_event_count:
            raise ValueError("Blocked event count cannot exceed total event count.")

        if self.human_review_required_count > self.total_event_count:
            raise ValueError("Human review count cannot exceed total event count.")

        if self.policy_review_required_count > self.total_event_count:
            raise ValueError("Policy review count cannot exceed total event count.")

        if sum(item.count for item in self.decision_counts) != self.total_event_count:
            raise ValueError("Decision counts must equal the total event count.")

        if sum(item.count for item in self.reason_code_counts) != self.total_event_count:
            raise ValueError("Reason counts must equal the total event count.")

        if len(self.snapshot_ids) != len(set(self.snapshot_ids)):
            raise ValueError("Report snapshot IDs must be unique.")

        return self


def _validate_query(
    query: DigitalTwinEvidenceEnforcementAnalyticsQuery | None,
) -> DigitalTwinEvidenceEnforcementAnalyticsQuery:
    if query is None:
        return DigitalTwinEvidenceEnforcementAnalyticsQuery()

    if not isinstance(query, DigitalTwinEvidenceEnforcementAnalyticsQuery):
        raise TypeError("query must be a DigitalTwinEvidenceEnforcementAnalyticsQuery instance.")

    return query


def _matching_enforcement_events(
    chain: DigitalTwinAuditChain,
    query: DigitalTwinEvidenceEnforcementAnalyticsQuery,
) -> tuple[DigitalTwinAuditEvent, ...]:
    """Return enforcement events matching every supplied filter."""
    matching: list[DigitalTwinAuditEvent] = []

    for event in chain.events:
        if event.event_type != "evidence_enforcement":
            continue

        decision = EvidenceEnforcementDecision(event.enforcement_decision)
        reason_code = EvidenceEnforcementReasonCode(event.enforcement_reason_code)

        if query.decisions is not None and decision not in query.decisions:
            continue

        if query.reason_codes is not None and reason_code not in query.reason_codes:
            continue

        if query.snapshot_ids is not None and event.snapshot_id not in query.snapshot_ids:
            continue

        if (
            query.min_sequence_number is not None
            and event.sequence_number < query.min_sequence_number
        ):
            continue

        if (
            query.max_sequence_number is not None
            and event.sequence_number > query.max_sequence_number
        ):
            continue

        if query.occurred_after is not None and event.occurred_at < query.occurred_after:
            continue

        if query.occurred_before is not None and event.occurred_at > query.occurred_before:
            continue

        matching.append(event)

    return tuple(matching)


def analyze_digital_twin_evidence_enforcement(
    chain: DigitalTwinAuditChain,
    query: DigitalTwinEvidenceEnforcementAnalyticsQuery | None = None,
) -> DigitalTwinEvidenceEnforcementAnalyticsReport:
    """Analyze verified enforcement events without mutating the source chain."""
    if not isinstance(chain, DigitalTwinAuditChain):
        raise TypeError("chain must be a DigitalTwinAuditChain instance.")

    validated_query = _validate_query(query)

    verify_digital_twin_audit_chain(chain)

    events = _matching_enforcement_events(chain, validated_query)

    if not events:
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

    decision_counts = tuple(
        DigitalTwinEvidenceDecisionCount(
            decision=decision,
            count=count,
        )
        for decision in EvidenceEnforcementDecision
        if (count := sum(event.enforcement_decision == decision.value for event in events))
    )

    reason_code_counts = tuple(
        DigitalTwinEvidenceReasonCount(
            reason_code=reason_code,
            count=count,
        )
        for reason_code in EvidenceEnforcementReasonCode
        if (count := sum(event.enforcement_reason_code == reason_code.value for event in events))
    )

    issue_totals: dict[str, int] = {}

    for event in events:
        for issue_code in event.issue_codes or ():
            issue_totals[issue_code] = issue_totals.get(issue_code, 0) + 1

    issue_code_counts = tuple(
        DigitalTwinEvidenceIssueCount(
            issue_code=issue_code,
            count=issue_totals[issue_code],
        )
        for issue_code in sorted(issue_totals)
    )

    return DigitalTwinEvidenceEnforcementAnalyticsReport(
        total_event_count=len(events),
        decision_counts=decision_counts,
        reason_code_counts=reason_code_counts,
        issue_code_counts=issue_code_counts,
        human_review_required_count=sum(event.human_review_required is True for event in events),
        policy_review_required_count=sum(event.require_human_review is True for event in events),
        blocked_event_count=sum(
            event.enforcement_decision == EvidenceEnforcementDecision.BLOCK.value
            for event in events
        ),
        first_sequence_number=events[0].sequence_number,
        last_sequence_number=events[-1].sequence_number,
        snapshot_ids=tuple(dict.fromkeys(event.snapshot_id for event in events)),
    )
