"""Import and validate portable digital twin audit evidence packages."""

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from buildsight.digital_twin.evidence_export import (
    EVIDENCE_SCHEMA_VERSION,
    DigitalTwinAuditEvidencePackage,
    verify_digital_twin_audit_evidence,
)


class DigitalTwinAuditEvidenceImportResult(BaseModel):
    """Structured result of importing and validating an evidence package."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    valid: bool
    package: DigitalTwinAuditEvidencePackage | None = None
    errors: tuple[str, ...] = Field(default_factory=tuple)

    @staticmethod
    def success(package: DigitalTwinAuditEvidencePackage):
        return DigitalTwinAuditEvidenceImportResult(
            valid=True,
            package=package,
            errors=(),
        )

    @staticmethod
    def failure(error: str):
        return DigitalTwinAuditEvidenceImportResult(
            valid=False,
            package=None,
            errors=(error,),
        )


def import_digital_twin_audit_evidence(
    serialized_json: str,
) -> DigitalTwinAuditEvidenceImportResult:
    """Parse and verify a serialized digital twin audit evidence package.

    Invalid input is returned as a structured failure instead of being
    accepted as a partially trusted package.
    """
    if not isinstance(serialized_json, str):
        raise TypeError("serialized_json must be a string.")

    try:
        package = DigitalTwinAuditEvidencePackage.model_validate_json(serialized_json)
    except ValidationError:
        return DigitalTwinAuditEvidenceImportResult.failure(
            "Evidence package JSON does not match the required package schema."
        )

    if package.schema_version != EVIDENCE_SCHEMA_VERSION:
        return DigitalTwinAuditEvidenceImportResult.failure(
            f"Unsupported evidence schema version: {package.schema_version}."
        )

    try:
        verify_digital_twin_audit_evidence(package)
    except (ValueError, TypeError, ValidationError):
        return DigitalTwinAuditEvidenceImportResult.failure(
            "Evidence package integrity verification failed."
        )

    return DigitalTwinAuditEvidenceImportResult.success(package)
