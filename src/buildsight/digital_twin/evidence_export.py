"""Portable evidence packages for digital twin audit chains."""

import hashlib
import json
from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from buildsight.digital_twin.audit_chain import (
    DigitalTwinAuditChain,
    DigitalTwinAuditEvent,
    verify_digital_twin_audit_chain,
)
from buildsight.digital_twin.audit_reporting import (
    AuditEventType,
    DigitalTwinAuditComplianceReport,
    generate_digital_twin_audit_compliance_report,
)

EVIDENCE_SCHEMA_VERSION = "1.0"


class DigitalTwinAuditEvidenceManifest(BaseModel):
    """Integrity metadata for an exported audit evidence package."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    algorithm: str = Field(pattern="^sha256$")
    digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    event_count: int = Field(ge=1)
    first_event_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    last_event_hash: str = Field(pattern=r"^[0-9a-f]{64}$")


class DigitalTwinAuditEvidencePackage(BaseModel):
    """Immutable, JSON-serializable audit evidence package."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: str = Field(pattern=r"^\d+\.\d+$")
    generated_at: datetime
    events: tuple[DigitalTwinAuditEvent, ...] = Field(min_length=1)
    compliance_report: DigitalTwinAuditComplianceReport
    manifest: DigitalTwinAuditEvidenceManifest

    @model_validator(mode="after")
    def validate_package_timestamp(self):
        if self.generated_at.tzinfo is None or self.generated_at.utcoffset() is None:
            raise ValueError("Evidence package timestamp must be timezone-aware.")
        return self

    def to_json(self) -> str:
        """Serialize the complete evidence package as deterministic JSON."""
        return json.dumps(
            self.model_dump(mode="json"),
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=True,
        )


def _package_payload(
    *,
    schema_version: str,
    generated_at: datetime,
    events: tuple[DigitalTwinAuditEvent, ...],
    compliance_report: DigitalTwinAuditComplianceReport,
) -> dict[str, Any]:
    """Build the canonical payload covered by the manifest digest."""
    return {
        "schema_version": schema_version,
        "generated_at": generated_at,
        "events": events,
        "compliance_report": compliance_report,
    }


def _calculate_manifest_digest(payload: dict[str, Any]) -> str:
    """Calculate SHA-256 over canonical JSON, including nested models."""

    def json_default(value: Any) -> Any:
        if isinstance(value, BaseModel):
            return value.model_dump(mode="json")
        if isinstance(value, datetime):
            return value.isoformat()
        raise TypeError(f"Unsupported evidence payload type: {type(value).__name__}")

    serialized = json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
        allow_nan=False,
        default=json_default,
    ).encode("utf-8")

    return hashlib.sha256(serialized).hexdigest()


def export_digital_twin_audit_evidence(
    chain: DigitalTwinAuditChain,
    *,
    required_event_types: tuple[AuditEventType, ...] = (
        "merge",
        "recovery",
        "compensation",
    ),
) -> DigitalTwinAuditEvidencePackage:
    """Export a verified audit chain with compliance report and manifest."""
    if not isinstance(chain, DigitalTwinAuditChain):
        raise TypeError("chain must be a DigitalTwinAuditChain instance.")

    verify_digital_twin_audit_chain(chain)

    generated_at = datetime.now(UTC)
    events = tuple(chain.events)

    report = generate_digital_twin_audit_compliance_report(
        chain,
        required_event_types=required_event_types,
    )

    payload = _package_payload(
        schema_version=EVIDENCE_SCHEMA_VERSION,
        generated_at=generated_at,
        events=events,
        compliance_report=report,
    )

    manifest = DigitalTwinAuditEvidenceManifest(
        algorithm="sha256",
        digest=_calculate_manifest_digest(payload),
        event_count=len(events),
        first_event_hash=events[0].event_hash,
        last_event_hash=events[-1].event_hash,
    )

    return DigitalTwinAuditEvidencePackage(
        schema_version=EVIDENCE_SCHEMA_VERSION,
        generated_at=generated_at,
        events=events,
        compliance_report=report,
        manifest=manifest,
    )


def verify_digital_twin_audit_evidence(
    package: DigitalTwinAuditEvidencePackage,
) -> bool:
    """Verify package digest, metadata, chain, and compliance report."""
    if not isinstance(package, DigitalTwinAuditEvidencePackage):
        raise TypeError("package must be a DigitalTwinAuditEvidencePackage instance.")

    payload = _package_payload(
        schema_version=package.schema_version,
        generated_at=package.generated_at,
        events=package.events,
        compliance_report=package.compliance_report,
    )

    expected_digest = _calculate_manifest_digest(payload)

    if package.manifest.digest != expected_digest:
        raise ValueError("Evidence manifest digest verification failed.")

    if package.manifest.algorithm != "sha256":
        raise ValueError("Unsupported evidence manifest algorithm.")

    if package.manifest.event_count != len(package.events):
        raise ValueError("Evidence manifest event count does not match.")

    if package.manifest.first_event_hash != package.events[0].event_hash:
        raise ValueError("Evidence manifest first event hash does not match.")

    if package.manifest.last_event_hash != package.events[-1].event_hash:
        raise ValueError("Evidence manifest last event hash does not match.")

    try:
        chain = DigitalTwinAuditChain(events=package.events)
        verify_digital_twin_audit_chain(chain)
    except (ValidationError, ValueError, TypeError) as exc:
        raise ValueError("Evidence audit chain integrity verification failed.") from exc

    try:
        expected_report = generate_digital_twin_audit_compliance_report(
            chain,
            required_event_types=package.compliance_report.required_event_types,
        )
    except (ValidationError, ValueError, TypeError, AttributeError) as exc:
        raise ValueError("Evidence compliance report could not be verified.") from exc

    actual_report = package.compliance_report.model_dump(
        mode="json",
        exclude={"generated_at"},
    )
    expected_report_data = expected_report.model_dump(
        mode="json",
        exclude={"generated_at"},
    )

    if actual_report != expected_report_data:
        raise ValueError("Evidence compliance report verification failed.")

    return True
