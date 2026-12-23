"""Portable exports for digital twin evidence enforcement analytics."""

import hashlib
import json
from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator

from buildsight.digital_twin.evidence_enforcement_analytics import (
    DigitalTwinEvidenceEnforcementAnalyticsReport,
)

ANALYTICS_EXPORT_SCHEMA_VERSION = "1.0"


class DigitalTwinEvidenceEnforcementAnalyticsExportManifest(BaseModel):
    """Integrity metadata for an exported analytics report."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    algorithm: str = Field(pattern="^sha256$")
    digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    report_event_count: int = Field(ge=0)


class DigitalTwinEvidenceEnforcementAnalyticsExportPackage(BaseModel):
    """Immutable, JSON-serializable analytics export package."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: str = Field(pattern=r"^\d+\.\d+$")
    generated_at: datetime
    report: DigitalTwinEvidenceEnforcementAnalyticsReport
    manifest: DigitalTwinEvidenceEnforcementAnalyticsExportManifest

    @model_validator(mode="after")
    def validate_package_timestamp(self):
        if self.generated_at.tzinfo is None or self.generated_at.utcoffset() is None:
            raise ValueError("Analytics export timestamp must be timezone-aware.")
        return self

    def to_json(self) -> str:
        """Serialize the complete analytics export as deterministic JSON."""
        return json.dumps(
            self.model_dump(mode="json"),
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=True,
            allow_nan=False,
        )


def _analytics_export_payload(
    *,
    schema_version: str,
    generated_at: datetime,
    report: DigitalTwinEvidenceEnforcementAnalyticsReport,
) -> dict[str, Any]:
    """Build the canonical payload covered by the export manifest."""
    return {
        "schema_version": schema_version,
        "generated_at": generated_at,
        "report": report,
    }


def _calculate_analytics_export_digest(payload: dict[str, Any]) -> str:
    """Calculate SHA-256 over canonical JSON, including nested models."""

    def json_default(value: Any) -> Any:
        if isinstance(value, BaseModel):
            return value.model_dump(mode="json")
        if isinstance(value, datetime):
            return value.isoformat()
        raise TypeError(f"Unsupported analytics export payload type: {type(value).__name__}")

    serialized = json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
        allow_nan=False,
        default=json_default,
    ).encode("utf-8")

    return hashlib.sha256(serialized).hexdigest()


def export_digital_twin_evidence_enforcement_analytics(
    report: DigitalTwinEvidenceEnforcementAnalyticsReport,
) -> DigitalTwinEvidenceEnforcementAnalyticsExportPackage:
    """Export an immutable analytics report with a SHA-256 integrity manifest."""
    if not isinstance(report, DigitalTwinEvidenceEnforcementAnalyticsReport):
        raise TypeError("report must be a DigitalTwinEvidenceEnforcementAnalyticsReport instance.")

    generated_at = datetime.now(UTC)

    payload = _analytics_export_payload(
        schema_version=ANALYTICS_EXPORT_SCHEMA_VERSION,
        generated_at=generated_at,
        report=report,
    )

    manifest = DigitalTwinEvidenceEnforcementAnalyticsExportManifest(
        algorithm="sha256",
        digest=_calculate_analytics_export_digest(payload),
        report_event_count=report.total_event_count,
    )

    return DigitalTwinEvidenceEnforcementAnalyticsExportPackage(
        schema_version=ANALYTICS_EXPORT_SCHEMA_VERSION,
        generated_at=generated_at,
        report=report,
        manifest=manifest,
    )


def verify_digital_twin_evidence_enforcement_analytics_export(
    package: DigitalTwinEvidenceEnforcementAnalyticsExportPackage,
) -> bool:
    """Verify export metadata and the SHA-256 digest of its analytics payload."""
    if not isinstance(package, DigitalTwinEvidenceEnforcementAnalyticsExportPackage):
        raise TypeError(
            "package must be a DigitalTwinEvidenceEnforcementAnalyticsExportPackage instance."
        )

    if package.manifest.algorithm != "sha256":
        raise ValueError("Unsupported analytics export manifest algorithm.")

    if package.manifest.report_event_count != package.report.total_event_count:
        raise ValueError("Analytics export manifest event count does not match.")

    payload = _analytics_export_payload(
        schema_version=package.schema_version,
        generated_at=package.generated_at,
        report=package.report,
    )

    expected_digest = _calculate_analytics_export_digest(payload)

    if package.manifest.digest != expected_digest:
        raise ValueError("Analytics export manifest digest verification failed.")

    return True
