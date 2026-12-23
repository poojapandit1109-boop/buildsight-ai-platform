"""Tests for structured digital twin evidence integrity validation."""

import json
from uuid import uuid4

import pytest

from buildsight.digital_twin import (
    DigitalTwinEvidenceIntegrityReport,
    EvidenceIntegrityFailureCode,
    EvidenceIntegrityStatus,
    append_digital_twin_audit_event,
    create_digital_twin_audit_chain,
    create_digital_twin_audit_event,
    export_digital_twin_audit_evidence,
    validate_digital_twin_evidence_integrity,
    validate_serialized_digital_twin_evidence_integrity,
)


@pytest.fixture
def package():
    snapshot_id = uuid4()
    event = create_digital_twin_audit_event(
        sequence_number=1,
        event_type="merge",
        snapshot_id=snapshot_id,
    )
    chain = create_digital_twin_audit_chain((event,))
    chain = append_digital_twin_audit_event(
        chain,
        event_type="recovery",
        snapshot_id=snapshot_id,
    )
    return export_digital_twin_audit_evidence(chain)


def test_valid_package(package):
    report = validate_digital_twin_evidence_integrity(package)

    assert isinstance(report, DigitalTwinEvidenceIntegrityReport)
    assert report.status == EvidenceIntegrityStatus.VALID
    assert report.valid
    assert report.ready_for_human_review
    assert report.issues == ()
    assert report.event_count == len(package.events)
    assert report.manifest_digest == package.manifest.digest


def test_serialized_package_matches_object_report(package):
    direct = validate_digital_twin_evidence_integrity(package)
    serialized = validate_serialized_digital_twin_evidence_integrity(package.to_json())
    assert direct == serialized


def test_pretty_json_is_accepted(package):
    serialized = json.dumps(json.loads(package.to_json()), indent=2)
    assert validate_serialized_digital_twin_evidence_integrity(serialized).valid


def test_digest_tampering_is_classified(package):
    payload = json.loads(package.to_json())
    payload["manifest"]["digest"] = "f" * 64

    report = validate_serialized_digital_twin_evidence_integrity(json.dumps(payload))

    assert not report.valid
    assert not report.ready_for_human_review
    assert report.issues[0].code == EvidenceIntegrityFailureCode.DIGEST_MISMATCH


@pytest.mark.parametrize(
    "field,value",
    [
        ("event_count", 999),
        ("first_event_hash", "f" * 64),
        ("last_event_hash", "f" * 64),
    ],
)
def test_manifest_tampering_is_classified(package, field, value):
    payload = json.loads(package.to_json())
    payload["manifest"][field] = value

    report = validate_serialized_digital_twin_evidence_integrity(json.dumps(payload))

    assert not report.valid
    assert report.issues[0].code == EvidenceIntegrityFailureCode.MANIFEST_MISMATCH


def test_event_tampering_is_detected(package):
    payload = json.loads(package.to_json())
    payload["events"][0]["event_hash"] = "f" * 64

    report = validate_serialized_digital_twin_evidence_integrity(json.dumps(payload))

    assert not report.valid
    assert report.issues[0].code == EvidenceIntegrityFailureCode.INVALID_SCHEMA


def test_compliance_tampering_is_detected(package):
    payload = json.loads(package.to_json())
    payload["compliance_report"]["event_count"] = 999

    report = validate_serialized_digital_twin_evidence_integrity(json.dumps(payload))

    assert not report.valid
    assert report.issues


@pytest.mark.parametrize("serialized", ["", "{", "null", "[]", "{}"])
def test_invalid_json_or_schema(serialized):
    report = validate_serialized_digital_twin_evidence_integrity(serialized)

    assert not report.valid
    assert report.issues[0].code == EvidenceIntegrityFailureCode.INVALID_SCHEMA


def test_unsupported_version(package):
    payload = json.loads(package.to_json())
    payload["schema_version"] = "99.0"

    report = validate_serialized_digital_twin_evidence_integrity(json.dumps(payload))

    assert not report.valid
    assert report.issues[0].code == EvidenceIntegrityFailureCode.UNSUPPORTED_VERSION


def test_report_is_deterministic(package):
    first = validate_digital_twin_evidence_integrity(package)
    second = validate_digital_twin_evidence_integrity(package)
    assert first == second


def test_validation_does_not_mutate_package(package):
    before = package.to_json()
    validate_digital_twin_evidence_integrity(package)
    assert package.to_json() == before


def test_report_is_frozen(package):
    report = validate_digital_twin_evidence_integrity(package)
    with pytest.raises(ValueError):
        report.status = EvidenceIntegrityStatus.INVALID


def test_invalid_argument_types():
    with pytest.raises(TypeError):
        validate_digital_twin_evidence_integrity(None)

    with pytest.raises(TypeError):
        validate_serialized_digital_twin_evidence_integrity(None)
