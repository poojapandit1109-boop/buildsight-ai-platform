"""Tests for portable digital twin audit evidence export."""

from uuid import uuid4

import pytest
from pydantic import ValidationError

from buildsight.digital_twin.audit_chain import (
    append_digital_twin_audit_event,
    create_digital_twin_audit_chain,
    create_digital_twin_audit_event,
)
from buildsight.digital_twin.evidence_export import (
    DigitalTwinAuditEvidencePackage,
    export_digital_twin_audit_evidence,
    verify_digital_twin_audit_evidence,
)


def _chain():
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
    chain = append_digital_twin_audit_event(
        chain,
        event_type="compensation",
        snapshot_id=snapshot_id,
    )

    return chain


def test_export_creates_sha256_manifest():
    package = export_digital_twin_audit_evidence(_chain())

    assert package.manifest.algorithm == "sha256"
    assert package.manifest.event_count == 3
    assert package.manifest.first_event_hash == package.events[0].event_hash
    assert package.manifest.last_event_hash == package.events[-1].event_hash
    assert len(package.manifest.digest) == 64


def test_exported_package_verifies():
    package = export_digital_twin_audit_evidence(_chain())

    assert verify_digital_twin_audit_evidence(package)


def test_export_supports_custom_compliance_requirements():
    package = export_digital_twin_audit_evidence(
        _chain(),
        required_event_types=("merge",),
    )

    assert package.compliance_report.required_event_types == ("merge",)
    assert package.compliance_report.compliance_passed
    assert verify_digital_twin_audit_evidence(package)


def test_export_rejects_invalid_chain_type():
    with pytest.raises(TypeError, match="DigitalTwinAuditChain"):
        export_digital_twin_audit_evidence(None)


def test_verifier_rejects_invalid_package_type():
    with pytest.raises(TypeError, match="DigitalTwinAuditEvidencePackage"):
        verify_digital_twin_audit_evidence(None)


def test_verifier_detects_modified_event_payload():
    package = export_digital_twin_audit_evidence(_chain())

    changed_event = package.events[0].model_copy(update={"event_hash": "f" * 64})
    changed_package = package.model_copy(update={"events": (changed_event, *package.events[1:])})

    with pytest.raises(ValueError, match="manifest digest"):
        verify_digital_twin_audit_evidence(changed_package)


def test_verifier_detects_modified_compliance_report():
    package = export_digital_twin_audit_evidence(_chain())

    changed_report = package.compliance_report.model_copy(update={"event_count": 99})
    changed_package = package.model_copy(update={"compliance_report": changed_report})

    with pytest.raises(ValueError, match="manifest digest"):
        verify_digital_twin_audit_evidence(changed_package)


def test_verifier_detects_modified_manifest_digest():
    package = export_digital_twin_audit_evidence(_chain())

    changed_manifest = package.manifest.model_copy(update={"digest": "f" * 64})
    changed_package = package.model_copy(update={"manifest": changed_manifest})

    with pytest.raises(ValueError, match="manifest digest"):
        verify_digital_twin_audit_evidence(changed_package)


def test_verifier_detects_modified_manifest_event_count():
    package = export_digital_twin_audit_evidence(_chain())

    changed_manifest = package.manifest.model_copy(update={"event_count": 2})
    changed_package = package.model_copy(update={"manifest": changed_manifest})

    with pytest.raises(ValueError, match="event count"):
        verify_digital_twin_audit_evidence(changed_package)


def test_verifier_detects_modified_manifest_boundary_hash():
    package = export_digital_twin_audit_evidence(_chain())

    changed_manifest = package.manifest.model_copy(update={"first_event_hash": "f" * 64})
    changed_package = package.model_copy(update={"manifest": changed_manifest})

    with pytest.raises(ValueError, match="first event hash"):
        verify_digital_twin_audit_evidence(changed_package)


def test_verifier_detects_broken_chain_link():
    from buildsight.digital_twin.evidence_export import (
        _calculate_manifest_digest,
        _package_payload,
    )

    package = export_digital_twin_audit_evidence(_chain())

    changed_event = package.events[1].model_copy(update={"previous_hash": "f" * 64})
    changed_events = (
        package.events[0],
        changed_event,
        package.events[2],
    )

    payload = _package_payload(
        schema_version=package.schema_version,
        generated_at=package.generated_at,
        events=changed_events,
        compliance_report=package.compliance_report,
    )

    changed_manifest = package.manifest.model_copy(
        update={"digest": _calculate_manifest_digest(payload)}
    )
    changed_package = package.model_copy(
        update={
            "events": changed_events,
            "manifest": changed_manifest,
        }
    )

    with pytest.raises(ValueError, match="chain integrity"):
        verify_digital_twin_audit_evidence(changed_package)


def test_package_serializes_to_json():
    package = export_digital_twin_audit_evidence(_chain())

    serialized = package.to_json()

    assert '"schema_version":"1.0"' in serialized
    assert '"algorithm":"sha256"' in serialized


def test_package_json_can_be_reconstructed():
    package = export_digital_twin_audit_evidence(_chain())

    reconstructed = DigitalTwinAuditEvidencePackage.model_validate_json(package.to_json())

    assert reconstructed == package
    assert verify_digital_twin_audit_evidence(reconstructed)


def test_package_model_is_immutable():
    package = export_digital_twin_audit_evidence(_chain())

    with pytest.raises(ValidationError):
        package.schema_version = "2.0"


def test_manifest_model_is_immutable():
    package = export_digital_twin_audit_evidence(_chain())

    with pytest.raises(ValidationError):
        package.manifest.event_count = 100


def test_export_does_not_mutate_original_chain():
    chain = _chain()
    original_events = chain.events

    export_digital_twin_audit_evidence(chain)

    assert chain.events == original_events
