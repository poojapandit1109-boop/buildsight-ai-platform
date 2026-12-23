"""Tests for digital twin audit evidence import and validation."""

import json

import pytest
from pydantic import ValidationError
from test_digital_twin_evidence_export import _chain

from buildsight.digital_twin.evidence_export import (
    EVIDENCE_SCHEMA_VERSION,
    export_digital_twin_audit_evidence,
)
from buildsight.digital_twin.evidence_import import (
    DigitalTwinAuditEvidenceImportResult,
    import_digital_twin_audit_evidence,
)


def _serialized_package():
    return export_digital_twin_audit_evidence(_chain()).to_json()


def test_import_accepts_valid_exported_package():
    serialized = _serialized_package()

    result = import_digital_twin_audit_evidence(serialized)

    assert result.valid
    assert result.package is not None
    assert result.errors == ()
    assert result.package.schema_version == EVIDENCE_SCHEMA_VERSION


def test_imported_package_matches_original_export():
    package = export_digital_twin_audit_evidence(_chain())

    result = import_digital_twin_audit_evidence(package.to_json())

    assert result.valid
    assert result.package == package


def test_imported_package_passes_manifest_and_chain_validation():
    result = import_digital_twin_audit_evidence(_serialized_package())

    assert result.valid
    assert result.package is not None
    assert len(result.package.events) == result.package.manifest.event_count


def test_import_rejects_malformed_json():
    result = import_digital_twin_audit_evidence("{invalid json")

    assert not result.valid
    assert result.package is None
    assert result.errors


def test_import_rejects_json_with_missing_required_fields():
    result = import_digital_twin_audit_evidence(
        json.dumps({"schema_version": EVIDENCE_SCHEMA_VERSION})
    )

    assert not result.valid
    assert result.package is None


def test_import_rejects_unsupported_schema_version():
    package = export_digital_twin_audit_evidence(_chain())

    payload = json.loads(package.to_json())
    payload["schema_version"] = "99.0"

    result = import_digital_twin_audit_evidence(
        json.dumps(payload, sort_keys=True, separators=(",", ":"))
    )

    assert not result.valid
    assert result.package is None
    assert "Unsupported evidence schema version" in result.errors[0]


def test_import_rejects_tampered_manifest_digest():
    package = export_digital_twin_audit_evidence(_chain())

    payload = json.loads(package.to_json())
    payload["manifest"]["digest"] = "f" * 64

    result = import_digital_twin_audit_evidence(
        json.dumps(payload, sort_keys=True, separators=(",", ":"))
    )

    assert not result.valid
    assert result.package is None
    assert "integrity verification failed" in result.errors[0]


def test_import_rejects_tampered_event_data():
    package = export_digital_twin_audit_evidence(_chain())

    payload = json.loads(package.to_json())
    payload["events"][0]["event_hash"] = "f" * 64

    result = import_digital_twin_audit_evidence(
        json.dumps(payload, sort_keys=True, separators=(",", ":"))
    )

    assert not result.valid
    assert result.package is None


def test_import_rejects_tampered_compliance_report():
    package = export_digital_twin_audit_evidence(_chain())

    payload = json.loads(package.to_json())
    payload["compliance_report"]["event_count"] = 999

    result = import_digital_twin_audit_evidence(
        json.dumps(payload, sort_keys=True, separators=(",", ":"))
    )

    assert not result.valid
    assert result.package is None


def test_import_rejects_non_string_input():
    with pytest.raises(TypeError, match="must be a string"):
        import_digital_twin_audit_evidence(None)


def test_import_result_is_immutable():
    result = DigitalTwinAuditEvidenceImportResult.failure("Invalid package.")

    with pytest.raises(ValidationError):
        result.valid = True


def test_failed_import_does_not_return_a_package():
    result = import_digital_twin_audit_evidence("not-json")

    assert result.valid is False
    assert result.package is None
    assert len(result.errors) == 1
