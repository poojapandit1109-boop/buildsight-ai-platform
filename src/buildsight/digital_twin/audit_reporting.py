"""Query and compliance reporting for digital twin audit chains."""

from datetime import UTC, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from buildsight.digital_twin.audit_chain import (
    DigitalTwinAuditChain,
    DigitalTwinAuditEvent,
    verify_digital_twin_audit_chain,
)

AuditEventType = Literal["merge", "recovery", "compensation", "evidence_enforcement"]

ALL_AUDIT_EVENT_TYPES: tuple[AuditEventType, ...] = (
    "merge",
    "recovery",
    "compensation",
)


class DigitalTwinAuditQuery(BaseModel):
    """Validated filters for querying an immutable audit chain."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    event_type: AuditEventType | None = None
    snapshot_id: UUID | None = None
    min_sequence_number: int | None = Field(default=None, ge=1)
    max_sequence_number: int | None = Field(default=None, ge=1)
    occurred_after: datetime | None = None
    occurred_before: datetime | None = None

    @model_validator(mode="after")
    def validate_filter_ranges(self):
        if (
            self.min_sequence_number is not None
            and self.max_sequence_number is not None
            and self.min_sequence_number > self.max_sequence_number
        ):
            raise ValueError("Minimum sequence number cannot exceed maximum.")

        if self.occurred_after is not None:
            if self.occurred_after.tzinfo is None or self.occurred_after.utcoffset() is None:
                raise ValueError("occurred_after must be timezone-aware.")

        if self.occurred_before is not None:
            if self.occurred_before.tzinfo is None or self.occurred_before.utcoffset() is None:
                raise ValueError("occurred_before must be timezone-aware.")

        if (
            self.occurred_after is not None
            and self.occurred_before is not None
            and self.occurred_after > self.occurred_before
        ):
            raise ValueError("occurred_after cannot exceed occurred_before.")

        return self


class DigitalTwinAuditComplianceReport(BaseModel):
    """Structured integrity and lifecycle-coverage report."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    generated_at: datetime
    chain_integrity_valid: bool
    compliance_passed: bool
    event_count: int = Field(ge=0)
    merge_event_count: int = Field(ge=0)
    recovery_event_count: int = Field(ge=0)
    compensation_event_count: int = Field(ge=0)
    enforcement_event_count: int = Field(default=0, ge=0)
    first_sequence_number: int | None = None
    last_sequence_number: int | None = None
    snapshot_ids: tuple[UUID, ...] = ()
    required_event_types: tuple[AuditEventType, ...]
    observed_event_types: tuple[AuditEventType, ...]
    missing_event_types: tuple[AuditEventType, ...]
    findings: tuple[str, ...] = ()

    @model_validator(mode="after")
    def validate_report_consistency(self):
        if self.generated_at.tzinfo is None or self.generated_at.utcoffset() is None:
            raise ValueError("Report timestamp must be timezone-aware.")

        if self.event_count != (
            self.merge_event_count
            + self.recovery_event_count
            + self.compensation_event_count
            + self.enforcement_event_count
        ):
            raise ValueError("Event counts do not match the total event count.")

        if self.event_count == 0:
            if self.first_sequence_number is not None or self.last_sequence_number is not None:
                raise ValueError("Empty reports cannot have sequence boundaries.")
        elif (
            self.first_sequence_number is None
            or self.last_sequence_number is None
            or self.first_sequence_number > self.last_sequence_number
        ):
            raise ValueError("Non-empty reports require valid sequence boundaries.")

        if self.compliance_passed != (self.chain_integrity_valid and not self.missing_event_types):
            raise ValueError("Compliance status does not match report findings.")

        return self


def query_digital_twin_audit_events(
    chain: DigitalTwinAuditChain,
    query: DigitalTwinAuditQuery | None = None,
) -> tuple[DigitalTwinAuditEvent, ...]:
    """Return matching events in their original chain order."""
    if not isinstance(chain, DigitalTwinAuditChain):
        raise TypeError("chain must be a DigitalTwinAuditChain instance.")

    if query is None:
        query = DigitalTwinAuditQuery()
    elif not isinstance(query, DigitalTwinAuditQuery):
        raise TypeError("query must be a DigitalTwinAuditQuery instance.")

    matching_events = []

    for event in chain.events:
        if query.event_type is not None and event.event_type != query.event_type:
            continue

        if query.snapshot_id is not None and event.snapshot_id != query.snapshot_id:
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

        matching_events.append(event)

    return tuple(matching_events)


def generate_digital_twin_audit_compliance_report(
    chain: DigitalTwinAuditChain,
    *,
    required_event_types: tuple[AuditEventType, ...] = ALL_AUDIT_EVENT_TYPES,
) -> DigitalTwinAuditComplianceReport:
    """Generate an integrity and configured lifecycle-coverage report."""
    if not isinstance(chain, DigitalTwinAuditChain):
        raise TypeError("chain must be a DigitalTwinAuditChain instance.")

    if not isinstance(required_event_types, (tuple, list)):
        raise TypeError("required_event_types must be a tuple or list.")

    required_types = tuple(required_event_types)

    if any(value not in ALL_AUDIT_EVENT_TYPES for value in required_types):
        raise ValueError("required_event_types contains an unsupported event type.")

    if len(required_types) != len(set(required_types)):
        raise ValueError("required_event_types must contain unique values.")

    try:
        chain_integrity_valid = verify_digital_twin_audit_chain(chain)
    except (TypeError, ValueError):
        chain_integrity_valid = False
    except Exception as exc:
        # Pydantic raises ValidationError for invalid copied/tampered models.
        from pydantic import ValidationError

        if not isinstance(exc, ValidationError):
            raise
        chain_integrity_valid = False

    events = chain.events

    observed_types = tuple(
        event_type
        for event_type in ALL_AUDIT_EVENT_TYPES
        if any(event.event_type == event_type for event in events)
    )

    missing_types = tuple(
        event_type for event_type in required_types if event_type not in observed_types
    )

    findings = []

    if not chain_integrity_valid:
        findings.append("Audit chain integrity verification failed.")

    for event_type in missing_types:
        findings.append(f"Required lifecycle event type is absent: {event_type}.")

    return DigitalTwinAuditComplianceReport(
        generated_at=datetime.now(UTC),
        chain_integrity_valid=chain_integrity_valid,
        compliance_passed=chain_integrity_valid and not missing_types,
        event_count=len(events),
        merge_event_count=sum(event.event_type == "merge" for event in events),
        recovery_event_count=sum(event.event_type == "recovery" for event in events),
        compensation_event_count=sum(event.event_type == "compensation" for event in events),
        enforcement_event_count=sum(event.event_type == "evidence_enforcement" for event in events),
        first_sequence_number=events[0].sequence_number if events else None,
        last_sequence_number=events[-1].sequence_number if events else None,
        snapshot_ids=tuple(dict.fromkeys(event.snapshot_id for event in events)),
        required_event_types=required_types,
        observed_event_types=observed_types,
        missing_event_types=missing_types,
        findings=tuple(findings),
    )
