import json
from datetime import datetime
from uuid import UUID

import pytest
from pydantic import ValidationError

from buildsight.digital_twin import (
    DigitalTwinEvidenceDecisionCount,
    DigitalTwinEvidenceEnforcementAnalyticsReport,
    DigitalTwinEvidenceIssueCount,
    DigitalTwinEvidenceReasonCount,
    EvidenceEnforcementDecision,
    EvidenceEnforcementReasonCode,
    export_digital_twin_evidence_enforcement_analytics,
    verify_digital_twin_evidence_enforcement_analytics_export,
)
from buildsight.digital_twin.evidence_enforcement_analytics_export import (
    ANALYTICS_EXPORT_SCHEMA_VERSION,
    DigitalTwinEvidenceEnforcementAnalyticsExportManifest,
    DigitalTwinEvidenceEnforcementAnalyticsExportPackage,
)

SNAPSHOT_A = UUID("00000000-0000-4000-8000-000000000074")
SNAPSHOT_B = UUID("00000000-0000-4000-8000-000000000075")


def _report():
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
        snapshot_ids=(SNAPSHOT_A, SNAPSHOT_B),
    )


@pytest.fixture
def report():
    return _report()


@pytest.fixture
def package(report):
    return export_digital_twin_evidence_enforcement_analytics(report)


def test_export_returns_expected_package_type(package):
    assert isinstance(package, DigitalTwinEvidenceEnforcementAnalyticsExportPackage)
    assert package.schema_version == ANALYTICS_EXPORT_SCHEMA_VERSION
    assert package.report.total_event_count == 5


def test_export_manifest_contains_sha256_digest(package):
    manifest = package.manifest

    assert isinstance(manifest, DigitalTwinEvidenceEnforcementAnalyticsExportManifest)
    assert manifest.algorithm == "sha256"
    assert len(manifest.digest) == 64
    assert all(character in "0123456789abcdef" for character in manifest.digest)
    assert manifest.report_event_count == 5


def test_export_package_timestamp_is_timezone_aware(package):
    assert package.generated_at.tzinfo is not None
    assert package.generated_at.utcoffset() is not None


def test_export_serializes_deterministic_json(package):
    first = package.to_json()
    second = package.to_json()

    assert first == second
    assert json.loads(first)["schema_version"] == ANALYTICS_EXPORT_SCHEMA_VERSION


def test_export_json_is_canonical(package):
    payload = json.loads(package.to_json())

    expected = json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
    )

    assert package.to_json() == expected


def test_export_preserves_complete_analytics_report(report, package):
    assert package.report.model_dump(mode="json") == report.model_dump(mode="json")


def test_export_does_not_mutate_source_report(report):
    before = report.model_dump(mode="json")

    export_digital_twin_evidence_enforcement_analytics(report)

    assert report.model_dump(mode="json") == before


def test_export_is_verifiable(package):
    assert verify_digital_twin_evidence_enforcement_analytics_export(package) is True


def test_verification_is_deterministic(package):
    first = verify_digital_twin_evidence_enforcement_analytics_export(package)
    second = verify_digital_twin_evidence_enforcement_analytics_export(package)

    assert first is True
    assert second is True


def test_report_tampering_is_detected(package):
    tampered_report = package.report.model_copy(update={"blocked_event_count": 1})
    tampered_package = package.model_copy(update={"report": tampered_report})

    with pytest.raises(ValueError, match="digest"):
        verify_digital_twin_evidence_enforcement_analytics_export(tampered_package)


def test_schema_version_tampering_is_detected(package):
    tampered_package = package.model_copy(update={"schema_version": "99.0"})

    with pytest.raises(ValueError, match="digest"):
        verify_digital_twin_evidence_enforcement_analytics_export(tampered_package)


def test_manifest_digest_tampering_is_detected(package):
    tampered_manifest = package.manifest.model_copy(update={"digest": "f" * 64})
    tampered_package = package.model_copy(update={"manifest": tampered_manifest})

    with pytest.raises(ValueError, match="digest"):
        verify_digital_twin_evidence_enforcement_analytics_export(tampered_package)


def test_manifest_algorithm_is_verified(package):
    tampered_manifest = package.manifest.model_copy(update={"algorithm": "md5"})
    tampered_package = package.model_copy(update={"manifest": tampered_manifest})

    with pytest.raises(ValueError, match="Unsupported"):
        verify_digital_twin_evidence_enforcement_analytics_export(tampered_package)


def test_manifest_event_count_is_verified(package):
    tampered_manifest = package.manifest.model_copy(update={"report_event_count": 4})
    tampered_package = package.model_copy(update={"manifest": tampered_manifest})

    with pytest.raises(ValueError, match="event count"):
        verify_digital_twin_evidence_enforcement_analytics_export(tampered_package)


def test_invalid_report_type_is_rejected():
    with pytest.raises(TypeError, match="DigitalTwinEvidenceEnforcementAnalyticsReport"):
        export_digital_twin_evidence_enforcement_analytics(None)


def test_invalid_package_type_is_rejected():
    with pytest.raises(TypeError, match="DigitalTwinEvidenceEnforcementAnalyticsExportPackage"):
        verify_digital_twin_evidence_enforcement_analytics_export(None)


def test_manifest_rejects_invalid_algorithm():
    with pytest.raises(ValidationError):
        DigitalTwinEvidenceEnforcementAnalyticsExportManifest(
            algorithm="md5",
            digest="a" * 64,
            report_event_count=5,
        )


def test_manifest_rejects_invalid_digest():
    with pytest.raises(ValidationError):
        DigitalTwinEvidenceEnforcementAnalyticsExportManifest(
            algorithm="sha256",
            digest="invalid",
            report_event_count=5,
        )


def test_manifest_accepts_zero_event_count():
    manifest = DigitalTwinEvidenceEnforcementAnalyticsExportManifest(
        algorithm="sha256",
        digest="a" * 64,
        report_event_count=0,
    )

    assert manifest.report_event_count == 0


def test_export_package_rejects_naive_timestamp(package):
    with pytest.raises(ValidationError, match="timezone-aware"):
        DigitalTwinEvidenceEnforcementAnalyticsExportPackage(
            schema_version=package.schema_version,
            generated_at=datetime(2026, 12, 23, 12, 0),
            report=package.report,
            manifest=package.manifest,
        )


def test_export_package_is_immutable(package):
    with pytest.raises(ValidationError):
        package.schema_version = "99.0"


def test_export_manifest_is_immutable(package):
    with pytest.raises(ValidationError):
        package.manifest.digest = "f" * 64


def test_export_package_rejects_extra_fields(package):
    payload = package.model_dump(mode="python")
    payload["unexpected"] = "not allowed"

    with pytest.raises(ValidationError):
        DigitalTwinEvidenceEnforcementAnalyticsExportPackage.model_validate(payload)


def test_empty_analytics_report_can_be_exported():
    empty_report = DigitalTwinEvidenceEnforcementAnalyticsReport(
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

    package = export_digital_twin_evidence_enforcement_analytics(empty_report)

    assert package.report.total_event_count == 0
    assert package.manifest.report_event_count == 0
    assert verify_digital_twin_evidence_enforcement_analytics_export(package)
