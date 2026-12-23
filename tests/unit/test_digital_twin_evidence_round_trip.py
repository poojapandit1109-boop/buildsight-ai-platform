"""Public API integration tests for evidence package round trips."""

import json
from uuid import uuid4

import pytest

from buildsight.digital_twin import (
    EVIDENCE_SCHEMA_VERSION,
    DigitalTwinAuditEvidenceImportResult,
    append_digital_twin_audit_event,
    create_digital_twin_audit_chain,
    create_digital_twin_audit_event,
    export_digital_twin_audit_evidence,
    import_digital_twin_audit_evidence,
    verify_digital_twin_audit_evidence,
)


@pytest.fixture
def audit_chain():
    snapshot_id = uuid4()
    first = create_digital_twin_audit_event(
        sequence_number=1,
        event_type="merge",
        snapshot_id=snapshot_id,
    )
    chain = create_digital_twin_audit_chain((first,))
    chain = append_digital_twin_audit_event(
        chain,
        event_type="recovery",
        snapshot_id=snapshot_id,
    )
    return append_digital_twin_audit_event(
        chain,
        event_type="compensation",
        snapshot_id=snapshot_id,
    )


def test_public_api_round_trip(audit_chain):
    package = export_digital_twin_audit_evidence(audit_chain)
    result = import_digital_twin_audit_evidence(package.to_json())

    assert isinstance(result, DigitalTwinAuditEvidenceImportResult)
    assert result.valid
    assert result.errors == ()
    assert result.package == package
    assert result.package is not None
    assert verify_digital_twin_audit_evidence(result.package)


def test_round_trip_preserves_audit_events(audit_chain):
    package = export_digital_twin_audit_evidence(audit_chain)
    result = import_digital_twin_audit_evidence(package.to_json())

    assert result.package is not None
    assert result.package.events == tuple(audit_chain.events)
    assert result.package.manifest.event_count == len(audit_chain.events)
    assert result.package.schema_version == EVIDENCE_SCHEMA_VERSION


def test_serialization_is_deterministic(audit_chain):
    package = export_digital_twin_audit_evidence(audit_chain)

    assert package.to_json() == package.to_json()

    result = import_digital_twin_audit_evidence(package.to_json())
    assert result.package is not None
    assert result.package.to_json() == package.to_json()


def test_round_trip_preserves_manifest(audit_chain):
    package = export_digital_twin_audit_evidence(audit_chain)
    result = import_digital_twin_audit_evidence(package.to_json())

    assert result.package is not None
    assert result.package.manifest == package.manifest
    assert result.package.manifest.first_event_hash == audit_chain.events[0].event_hash
    assert result.package.manifest.last_event_hash == audit_chain.events[-1].event_hash


def test_round_trip_preserves_custom_compliance(audit_chain):
    package = export_digital_twin_audit_evidence(
        audit_chain,
        required_event_types=("merge",),
    )
    result = import_digital_twin_audit_evidence(package.to_json())

    assert result.package is not None
    assert result.package.compliance_report == package.compliance_report
    assert result.package.compliance_report.required_event_types == ("merge",)
    assert verify_digital_twin_audit_evidence(result.package)


@pytest.mark.parametrize(
    "field",
    [
        "digest",
        "event_count",
        "first_event_hash",
        "last_event_hash",
    ],
)
def test_import_rejects_tampered_manifest(audit_chain, field):
    package = export_digital_twin_audit_evidence(audit_chain)
    payload = json.loads(package.to_json())

    payload["manifest"][field] = 999 if field == "event_count" else "f" * 64

    result = import_digital_twin_audit_evidence(json.dumps(payload))

    assert not result.valid
    assert result.package is None
    assert result.errors


@pytest.mark.parametrize(
    "field",
    ["event_hash", "previous_hash"],
)
def test_import_rejects_tampered_event(audit_chain, field):
    package = export_digital_twin_audit_evidence(audit_chain)
    payload = json.loads(package.to_json())
    payload["events"][1][field] = "f" * 64

    result = import_digital_twin_audit_evidence(json.dumps(payload))

    assert not result.valid
    assert result.package is None
    assert result.errors


def test_import_rejects_tampered_compliance(audit_chain):
    package = export_digital_twin_audit_evidence(audit_chain)
    payload = json.loads(package.to_json())
    payload["compliance_report"]["event_count"] = 999

    result = import_digital_twin_audit_evidence(json.dumps(payload))

    assert not result.valid
    assert result.package is None
    assert result.errors


def test_import_rejects_truncated_json(audit_chain):
    package = export_digital_twin_audit_evidence(audit_chain)

    result = import_digital_twin_audit_evidence(package.to_json()[:-10])

    assert not result.valid
    assert result.package is None
    assert result.errors


def test_import_accepts_pretty_printed_json(audit_chain):
    package = export_digital_twin_audit_evidence(audit_chain)
    pretty = json.dumps(json.loads(package.to_json()), indent=2)

    result = import_digital_twin_audit_evidence(pretty)

    assert result.valid
    assert result.package == package


def test_round_trip_does_not_mutate_chain(audit_chain):
    original = audit_chain.model_dump(mode="json")
    package = export_digital_twin_audit_evidence(audit_chain)
    result = import_digital_twin_audit_evidence(package.to_json())

    assert result.valid
    assert audit_chain.model_dump(mode="json") == original
