"""Deterministic enforcement decisions for digital twin evidence integrity."""

from enum import StrEnum

from pydantic import BaseModel, ConfigDict

from buildsight.digital_twin.evidence_integrity import (
    DigitalTwinEvidenceIntegrityReport,
    EvidenceIntegrityStatus,
)


class EvidenceEnforcementDecision(StrEnum):
    """Permitted downstream action for an evidence package."""

    ALLOW = "allow"
    REQUIRE_HUMAN_REVIEW = "require_human_review"
    BLOCK = "block"


class EvidenceEnforcementReasonCode(StrEnum):
    """Machine-readable explanation for an enforcement decision."""

    VALIDATED_EVIDENCE = "validated_evidence"
    HUMAN_REVIEW_REQUIRED = "human_review_required"
    INTEGRITY_FAILURE = "integrity_failure"


class DigitalTwinEvidenceEnforcementPolicy(BaseModel):
    """Immutable policy controlling evidence acceptance."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    require_human_review: bool = False


class DigitalTwinEvidenceEnforcementResult(BaseModel):
    """Immutable, auditable evidence enforcement decision."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    decision: EvidenceEnforcementDecision
    reason_code: EvidenceEnforcementReasonCode
    schema_version: str | None = None
    manifest_digest: str | None = None
    event_count: int
    issue_codes: tuple[str, ...] = ()
    human_review_required: bool
    policy: DigitalTwinEvidenceEnforcementPolicy

    @property
    def permitted(self) -> bool:
        """Whether evidence is approved for automatic downstream use."""
        return self.decision == EvidenceEnforcementDecision.ALLOW

    @property
    def blocked(self) -> bool:
        """Whether evidence must be rejected."""
        return self.decision == EvidenceEnforcementDecision.BLOCK


def enforce_digital_twin_evidence_integrity(
    report: DigitalTwinEvidenceIntegrityReport,
    policy: DigitalTwinEvidenceEnforcementPolicy | None = None,
) -> DigitalTwinEvidenceEnforcementResult:
    """Convert an integrity report into a deterministic enforcement decision.

    Invalid evidence is always blocked. Valid evidence may require human
    review according to the supplied policy.
    """
    if not isinstance(report, DigitalTwinEvidenceIntegrityReport):
        raise TypeError("report must be a DigitalTwinEvidenceIntegrityReport instance.")

    if policy is None:
        policy = DigitalTwinEvidenceEnforcementPolicy()
    elif not isinstance(policy, DigitalTwinEvidenceEnforcementPolicy):
        raise TypeError("policy must be a DigitalTwinEvidenceEnforcementPolicy instance.")

    issue_codes = tuple(issue.code.value for issue in report.issues)

    if report.status != EvidenceIntegrityStatus.VALID:
        return DigitalTwinEvidenceEnforcementResult(
            decision=EvidenceEnforcementDecision.BLOCK,
            reason_code=EvidenceEnforcementReasonCode.INTEGRITY_FAILURE,
            schema_version=report.schema_version,
            manifest_digest=report.manifest_digest,
            event_count=report.event_count,
            issue_codes=issue_codes,
            human_review_required=False,
            policy=policy,
        )

    if policy.require_human_review:
        return DigitalTwinEvidenceEnforcementResult(
            decision=EvidenceEnforcementDecision.REQUIRE_HUMAN_REVIEW,
            reason_code=EvidenceEnforcementReasonCode.HUMAN_REVIEW_REQUIRED,
            schema_version=report.schema_version,
            manifest_digest=report.manifest_digest,
            event_count=report.event_count,
            issue_codes=issue_codes,
            human_review_required=True,
            policy=policy,
        )

    return DigitalTwinEvidenceEnforcementResult(
        decision=EvidenceEnforcementDecision.ALLOW,
        reason_code=EvidenceEnforcementReasonCode.VALIDATED_EVIDENCE,
        schema_version=report.schema_version,
        manifest_digest=report.manifest_digest,
        event_count=report.event_count,
        issue_codes=issue_codes,
        human_review_required=False,
        policy=policy,
    )
