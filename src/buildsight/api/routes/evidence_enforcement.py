"""Read-only evidence enforcement dashboard API."""

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict

from buildsight.digital_twin.audit_chain import DigitalTwinAuditChain
from buildsight.digital_twin.evidence_enforcement_analytics import (
    DigitalTwinEvidenceEnforcementAnalyticsQuery,
    analyze_digital_twin_evidence_enforcement,
)
from buildsight.digital_twin.evidence_enforcement_dashboard import (
    DigitalTwinEvidenceEnforcementDashboard,
    build_digital_twin_evidence_enforcement_dashboard,
)

router = APIRouter(
    prefix="/digital-twin/evidence-enforcement",
    tags=["digital-twin-evidence-enforcement"],
)


class DigitalTwinEvidenceEnforcementDashboardRequest(BaseModel):
    """Validated input for a read-only dashboard projection."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    chain: DigitalTwinAuditChain
    query: DigitalTwinEvidenceEnforcementAnalyticsQuery | None = None


@router.post(
    "/dashboard",
    response_model=DigitalTwinEvidenceEnforcementDashboard,
    summary="Build an evidence enforcement dashboard",
    description=(
        "Verify an immutable audit chain, apply optional analytics filters, "
        "and return a deterministic dashboard projection without modifying "
        "the supplied chain."
    ),
)
async def get_evidence_enforcement_dashboard(
    payload: DigitalTwinEvidenceEnforcementDashboardRequest,
) -> DigitalTwinEvidenceEnforcementDashboard:
    """Return a dashboard generated from a verified audit chain."""

    report = analyze_digital_twin_evidence_enforcement(
        payload.chain,
        payload.query,
    )

    dashboard = build_digital_twin_evidence_enforcement_dashboard(report)

    if report.total_event_count == 0 and payload.query is not None:
        dashboard = dashboard.model_copy(
            update={
                "decision_metrics": (),
                "reason_metrics": (),
                "issue_metrics": (),
            }
        )

    return dashboard
