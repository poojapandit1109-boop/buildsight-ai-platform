"""API tests for the evidence enforcement dashboard."""

from datetime import UTC, datetime
from uuid import UUID, uuid4

from fastapi.testclient import TestClient

from buildsight.api.app import create_app
from buildsight.core.config import Settings
from buildsight.digital_twin.audit_chain import (
    append_digital_twin_audit_event,
    create_digital_twin_audit_chain,
    create_digital_twin_audit_event,
)


def _enforcement_chain():
    snapshot_id = UUID("12345678-1234-5678-1234-567812345678")
    occurred_at = datetime(2026, 12, 23, 10, 0, tzinfo=UTC)

    first_event = create_digital_twin_audit_event(
        sequence_number=1,
        event_type="evidence_enforcement",
        snapshot_id=snapshot_id,
        occurred_at=occurred_at,
        enforcement_decision="allow",
        enforcement_reason_code="validated_evidence",
        evidence_schema_version="1.0",
        manifest_digest="a" * 64,
        evidence_event_count=1,
        issue_codes=(),
        human_review_required=False,
        require_human_review=False,
    )

    chain = create_digital_twin_audit_chain((first_event,))

    return append_digital_twin_audit_event(
        chain,
        event_type="evidence_enforcement",
        snapshot_id=snapshot_id,
        occurred_at=datetime(2026, 12, 23, 10, 5, tzinfo=UTC),
        enforcement_decision="block",
        enforcement_reason_code="integrity_failure",
        evidence_schema_version="1.0",
        manifest_digest="b" * 64,
        evidence_event_count=1,
        issue_codes=("digest_mismatch",),
        human_review_required=False,
        require_human_review=False,
    )


def _client():
    settings = Settings(
        _env_file=None,
        app_env="testing",
        debug=False,
        llm_provider="mock",
    )
    return TestClient(create_app(settings))


def _request_body(chain, query=None):
    body = {"chain": chain.model_dump(mode="json")}
    if query is not None:
        body["query"] = query
    return body


def test_dashboard_endpoint_returns_verified_dashboard():
    chain = _enforcement_chain()

    response = _client().post(
        "/digital-twin/evidence-enforcement/dashboard",
        json=_request_body(chain),
    )

    assert response.status_code == 200
    body = response.json()

    assert body["total_event_count"] == 2
    assert body["allowed_event_count"] == 1
    assert body["blocked_event_count"] == 1
    assert body["human_review_event_count"] == 0
    assert body["allowed_percentage"] == 50.0
    assert body["blocked_percentage"] == 50.0
    assert body["first_sequence_number"] == 1
    assert body["last_sequence_number"] == 2
    assert body["unique_snapshot_count"] == 1
    assert len(body["decision_metrics"]) == 3
    assert len(body["reason_metrics"]) == 3
    assert body["issue_metrics"][0]["issue_code"] == "digest_mismatch"


def test_dashboard_endpoint_supports_analytics_filters():
    chain = _enforcement_chain()

    response = _client().post(
        "/digital-twin/evidence-enforcement/dashboard",
        json=_request_body(
            chain,
            {"decisions": ["allow"], "min_sequence_number": 1},
        ),
    )

    assert response.status_code == 200
    body = response.json()

    assert body["total_event_count"] == 1
    assert body["allowed_event_count"] == 1
    assert body["blocked_event_count"] == 0
    assert body["allowed_percentage"] == 100.0
    assert body["first_sequence_number"] == 1
    assert body["last_sequence_number"] == 1


def test_dashboard_endpoint_returns_empty_projection_when_no_events_match():
    chain = _enforcement_chain()

    response = _client().post(
        "/digital-twin/evidence-enforcement/dashboard",
        json=_request_body(chain, {"decisions": ["require_human_review"]}),
    )

    assert response.status_code == 200
    body = response.json()

    assert body["total_event_count"] == 0
    assert body["allowed_event_count"] == 0
    assert body["human_review_event_count"] == 0
    assert body["blocked_event_count"] == 0
    assert body["allowed_percentage"] == 0.0
    assert body["first_sequence_number"] is None
    assert body["last_sequence_number"] is None
    assert body["unique_snapshot_count"] == 0
    assert body["decision_metrics"] == []
    assert body["reason_metrics"] == []
    assert body["issue_metrics"] == []


def test_dashboard_endpoint_accepts_chain_without_enforcement_events():
    event = create_digital_twin_audit_event(
        sequence_number=1,
        event_type="merge",
        snapshot_id=uuid4(),
        occurred_at=datetime(2026, 12, 23, 10, 0, tzinfo=UTC),
    )
    chain = create_digital_twin_audit_chain((event,))

    response = _client().post(
        "/digital-twin/evidence-enforcement/dashboard",
        json=_request_body(chain),
    )

    assert response.status_code == 200
    assert response.json()["total_event_count"] == 0
    assert response.json()["allowed_percentage"] == 0.0


def test_dashboard_endpoint_rejects_duplicate_filter_values():
    chain = _enforcement_chain()

    response = _client().post(
        "/digital-twin/evidence-enforcement/dashboard",
        json=_request_body(chain, {"decisions": ["allow", "allow"]}),
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


def test_dashboard_endpoint_rejects_invalid_sequence_range():
    chain = _enforcement_chain()

    response = _client().post(
        "/digital-twin/evidence-enforcement/dashboard",
        json=_request_body(
            chain,
            {"min_sequence_number": 2, "max_sequence_number": 1},
        ),
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


def test_dashboard_endpoint_rejects_invalid_audit_chain():
    chain = _enforcement_chain()
    body = _request_body(chain)
    body["chain"]["events"][0]["event_hash"] = "0" * 64

    response = _client().post(
        "/digital-twin/evidence-enforcement/dashboard",
        json=body,
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


def test_dashboard_endpoint_rejects_unexpected_request_fields():
    chain = _enforcement_chain()
    body = _request_body(chain)
    body["unexpected"] = "not-allowed"

    response = _client().post(
        "/digital-twin/evidence-enforcement/dashboard",
        json=body,
    )

    assert response.status_code == 422


def test_dashboard_endpoint_is_registered_in_openapi():
    schema = _client().app.openapi()
    path = "/digital-twin/evidence-enforcement/dashboard"

    assert path in schema["paths"]
    assert "post" in schema["paths"][path]
