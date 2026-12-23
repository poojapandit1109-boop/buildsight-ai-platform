"""Structured integrity validation for portable audit evidence."""

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

from buildsight.digital_twin.evidence_export import (
    EVIDENCE_SCHEMA_VERSION,
    DigitalTwinAuditEvidencePackage,
    verify_digital_twin_audit_evidence,
)


class EvidenceIntegrityStatus(StrEnum):
    VALID = "valid"
    INVALID = "invalid"


class EvidenceIntegrityFailureCode(StrEnum):
    INVALID_SCHEMA = "invalid_schema"
    UNSUPPORTED_VERSION = "unsupported_version"
    DIGEST_MISMATCH = "digest_mismatch"
    MANIFEST_MISMATCH = "manifest_mismatch"
    AUDIT_CHAIN_INVALID = "audit_chain_invalid"
    COMPLIANCE_INVALID = "compliance_invalid"
    VERIFICATION_FAILED = "verification_failed"


class DigitalTwinEvidenceIntegrityIssue(BaseModel):
    """A classified integrity failure."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    code: EvidenceIntegrityFailureCode
    message: str


class DigitalTwinEvidenceIntegrityReport(BaseModel):
    """Immutable integrity assessment of an evidence package."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    status: EvidenceIntegrityStatus
    schema_version: str | None = None
    manifest_digest: str | None = None
    event_count: int = Field(default=0, ge=0)
    issues: tuple[DigitalTwinEvidenceIntegrityIssue, ...] = ()

    @property
    def valid(self) -> bool:
        return self.status == EvidenceIntegrityStatus.VALID

    @property
    def ready_for_human_review(self) -> bool:
        return self.valid


def _classify_failure(message: str) -> EvidenceIntegrityFailureCode:
    if "manifest digest" in message:
        return EvidenceIntegrityFailureCode.DIGEST_MISMATCH
    if "manifest" in message:
        return EvidenceIntegrityFailureCode.MANIFEST_MISMATCH
    if "audit chain" in message:
        return EvidenceIntegrityFailureCode.AUDIT_CHAIN_INVALID
    if "compliance report" in message:
        return EvidenceIntegrityFailureCode.COMPLIANCE_INVALID
    return EvidenceIntegrityFailureCode.VERIFICATION_FAILED


def _failure(
    code: EvidenceIntegrityFailureCode,
    message: str,
    package: DigitalTwinAuditEvidencePackage | None = None,
) -> DigitalTwinEvidenceIntegrityReport:
    return DigitalTwinEvidenceIntegrityReport(
        status=EvidenceIntegrityStatus.INVALID,
        schema_version=package.schema_version if package else None,
        manifest_digest=package.manifest.digest if package else None,
        event_count=len(package.events) if package else 0,
        issues=(DigitalTwinEvidenceIntegrityIssue(code=code, message=message),),
    )


def validate_digital_twin_evidence_integrity(
    package: DigitalTwinAuditEvidencePackage,
) -> DigitalTwinEvidenceIntegrityReport:
    """Validate an evidence package using the existing verifier."""
    if not isinstance(package, DigitalTwinAuditEvidencePackage):
        raise TypeError("package must be a DigitalTwinAuditEvidencePackage instance.")

    if package.schema_version != EVIDENCE_SCHEMA_VERSION:
        return _failure(
            EvidenceIntegrityFailureCode.UNSUPPORTED_VERSION,
            f"Unsupported evidence schema version: {package.schema_version}.",
            package,
        )

    try:
        verify_digital_twin_audit_evidence(package)
    except (ValueError, TypeError) as exc:
        message = str(exc)
        return _failure(_classify_failure(message), message, package)

    return DigitalTwinEvidenceIntegrityReport(
        status=EvidenceIntegrityStatus.VALID,
        schema_version=package.schema_version,
        manifest_digest=package.manifest.digest,
        event_count=len(package.events),
    )


def validate_serialized_digital_twin_evidence_integrity(
    serialized_json: str,
) -> DigitalTwinEvidenceIntegrityReport:
    """Validate serialized evidence without accepting partially trusted data."""
    if not isinstance(serialized_json, str):
        raise TypeError("serialized_json must be a string.")

    try:
        package = DigitalTwinAuditEvidencePackage.model_validate_json(serialized_json)
    except ValueError:
        return _failure(
            EvidenceIntegrityFailureCode.INVALID_SCHEMA,
            "Evidence package JSON does not match the required package schema.",
        )

    return validate_digital_twin_evidence_integrity(package)
