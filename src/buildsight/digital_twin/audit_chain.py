"""Immutable SHA-256 audit chains for digital twin lifecycle events."""

import hashlib
import json
import re
from datetime import UTC, datetime
from typing import Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, model_validator

GENESIS_HASH = "0" * 64
HASH_PATTERN = re.compile(r"^[0-9a-f]{64}$")

AuditEventType = Literal["merge", "recovery", "compensation"]


def _canonical_event_payload(
    *,
    event_id: UUID,
    sequence_number: int,
    event_type: AuditEventType,
    snapshot_id: UUID,
    related_snapshot_ids: tuple[UUID, ...],
    occurred_at: datetime,
    previous_hash: str,
) -> bytes:
    """Serialize event fields deterministically for hashing."""
    payload = {
        "event_id": str(event_id),
        "sequence_number": sequence_number,
        "event_type": event_type,
        "snapshot_id": str(snapshot_id),
        "related_snapshot_ids": sorted(str(value) for value in related_snapshot_ids),
        "occurred_at": occurred_at.astimezone(UTC).isoformat(),
        "previous_hash": previous_hash,
    }

    return json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
    ).encode("utf-8")


def _calculate_event_hash(
    *,
    event_id: UUID,
    sequence_number: int,
    event_type: AuditEventType,
    snapshot_id: UUID,
    related_snapshot_ids: tuple[UUID, ...],
    occurred_at: datetime,
    previous_hash: str,
) -> str:
    payload = _canonical_event_payload(
        event_id=event_id,
        sequence_number=sequence_number,
        event_type=event_type,
        snapshot_id=snapshot_id,
        related_snapshot_ids=related_snapshot_ids,
        occurred_at=occurred_at,
        previous_hash=previous_hash,
    )
    return hashlib.sha256(payload).hexdigest()


class DigitalTwinAuditEvent(BaseModel):
    """One immutable, hash-linked digital twin lifecycle event."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    event_id: UUID = Field(default_factory=uuid4)
    sequence_number: int = Field(ge=1)
    event_type: AuditEventType
    snapshot_id: UUID
    related_snapshot_ids: tuple[UUID, ...] = ()
    occurred_at: datetime
    previous_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    event_hash: str = Field(pattern=r"^[0-9a-f]{64}$")

    @model_validator(mode="after")
    def validate_event_integrity(self):
        if self.occurred_at.tzinfo is None or self.occurred_at.utcoffset() is None:
            raise ValueError("Audit event timestamps must be timezone-aware.")

        if len(self.related_snapshot_ids) != len(set(self.related_snapshot_ids)):
            raise ValueError("Related snapshot IDs must be unique.")

        expected_hash = _calculate_event_hash(
            event_id=self.event_id,
            sequence_number=self.sequence_number,
            event_type=self.event_type,
            snapshot_id=self.snapshot_id,
            related_snapshot_ids=self.related_snapshot_ids,
            occurred_at=self.occurred_at,
            previous_hash=self.previous_hash,
        )

        if self.event_hash != expected_hash:
            raise ValueError("Audit event hash does not match its canonical payload.")

        return self


class DigitalTwinAuditChain(BaseModel):
    """Immutable ordered collection of hash-linked audit events."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    events: tuple[DigitalTwinAuditEvent, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_chain_integrity(self):
        event_ids = [event.event_id for event in self.events]

        if len(event_ids) != len(set(event_ids)):
            raise ValueError("Audit event IDs must be unique.")

        expected_previous_hash = GENESIS_HASH

        for expected_sequence, event in enumerate(self.events, start=1):
            if event.sequence_number != expected_sequence:
                raise ValueError("Audit event sequence numbers must be contiguous.")

            if event.previous_hash != expected_previous_hash:
                raise ValueError("Audit chain contains an invalid previous-hash link.")

            expected_hash = _calculate_event_hash(
                event_id=event.event_id,
                sequence_number=event.sequence_number,
                event_type=event.event_type,
                snapshot_id=event.snapshot_id,
                related_snapshot_ids=event.related_snapshot_ids,
                occurred_at=event.occurred_at,
                previous_hash=event.previous_hash,
            )

            if event.event_hash != expected_hash:
                raise ValueError("Audit chain contains an invalid event hash.")

            expected_previous_hash = event.event_hash

        return self


def create_digital_twin_audit_event(
    *,
    sequence_number: int,
    event_type: AuditEventType,
    snapshot_id: UUID,
    related_snapshot_ids: tuple[UUID, ...] = (),
    occurred_at: datetime | None = None,
    previous_hash: str = GENESIS_HASH,
    event_id: UUID | None = None,
) -> DigitalTwinAuditEvent:
    """Create one event with a canonical SHA-256 digest."""
    if isinstance(sequence_number, bool) or not isinstance(sequence_number, int):
        raise TypeError("sequence_number must be an integer.")

    if sequence_number < 1:
        raise ValueError("sequence_number must be positive.")

    if not isinstance(snapshot_id, UUID):
        raise TypeError("snapshot_id must be a UUID.")

    if not isinstance(related_snapshot_ids, (tuple, list)):
        raise TypeError("related_snapshot_ids must be a tuple or list.")

    related_ids = tuple(related_snapshot_ids)

    if any(not isinstance(value, UUID) for value in related_ids):
        raise TypeError("Every related snapshot ID must be a UUID.")

    if len(related_ids) != len(set(related_ids)):
        raise ValueError("Related snapshot IDs must be unique.")

    timestamp = occurred_at or datetime.now(UTC)

    if not isinstance(timestamp, datetime):
        raise TypeError("occurred_at must be a datetime.")

    if timestamp.tzinfo is None or timestamp.utcoffset() is None:
        raise ValueError("Audit event timestamps must be timezone-aware.")

    if not isinstance(previous_hash, str) or not HASH_PATTERN.fullmatch(previous_hash):
        raise ValueError("previous_hash must be a lowercase SHA-256 hex digest.")

    identifier = event_id or uuid4()

    if not isinstance(identifier, UUID):
        raise TypeError("event_id must be a UUID.")

    if event_type not in ("merge", "recovery", "compensation"):
        raise ValueError("Unsupported digital twin audit event type.")

    digest = _calculate_event_hash(
        event_id=identifier,
        sequence_number=sequence_number,
        event_type=event_type,
        snapshot_id=snapshot_id,
        related_snapshot_ids=related_ids,
        occurred_at=timestamp,
        previous_hash=previous_hash,
    )

    return DigitalTwinAuditEvent(
        event_id=identifier,
        sequence_number=sequence_number,
        event_type=event_type,
        snapshot_id=snapshot_id,
        related_snapshot_ids=related_ids,
        occurred_at=timestamp,
        previous_hash=previous_hash,
        event_hash=digest,
    )


def create_digital_twin_audit_chain(
    events: tuple[DigitalTwinAuditEvent, ...],
) -> DigitalTwinAuditChain:
    """Create and validate an immutable audit chain."""
    if not isinstance(events, (tuple, list)):
        raise TypeError("events must be a tuple or list.")

    if not events:
        raise ValueError("An audit chain must contain at least one event.")

    if any(not isinstance(event, DigitalTwinAuditEvent) for event in events):
        raise TypeError("Every event must be a DigitalTwinAuditEvent instance.")

    return DigitalTwinAuditChain(events=tuple(events))


def append_digital_twin_audit_event(
    chain: DigitalTwinAuditChain,
    *,
    event_type: AuditEventType,
    snapshot_id: UUID,
    related_snapshot_ids: tuple[UUID, ...] = (),
    occurred_at: datetime | None = None,
    event_id: UUID | None = None,
) -> DigitalTwinAuditChain:
    """Return a new chain with one event appended; never mutate the old chain."""
    if not isinstance(chain, DigitalTwinAuditChain):
        raise TypeError("chain must be a DigitalTwinAuditChain instance.")

    last_event = chain.events[-1]

    event = create_digital_twin_audit_event(
        sequence_number=last_event.sequence_number + 1,
        event_type=event_type,
        snapshot_id=snapshot_id,
        related_snapshot_ids=related_snapshot_ids,
        occurred_at=occurred_at,
        previous_hash=last_event.event_hash,
        event_id=event_id,
    )

    return DigitalTwinAuditChain(events=(*chain.events, event))


def verify_digital_twin_audit_chain(chain: DigitalTwinAuditChain) -> bool:
    """Revalidate a chain and return whether its full hash linkage is intact."""
    if not isinstance(chain, DigitalTwinAuditChain):
        raise TypeError("chain must be a DigitalTwinAuditChain instance.")

    DigitalTwinAuditChain.model_validate(chain.model_dump())
    return True
