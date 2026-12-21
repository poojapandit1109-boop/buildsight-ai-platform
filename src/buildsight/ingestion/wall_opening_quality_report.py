"""Structured quality reports for wall-opening validation."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from buildsight.ingestion.wall_opening_validator import (
    MAX_WALL_OPENING_VALIDATIONS,
    WallOpeningValidationFinding,
    WallOpeningValidationResult,
)

Severity = Literal["error", "warning", "info"]
ReviewStatus = Literal["clear", "review_required", "blocked"]


class WallOpeningQualityFinding(BaseModel):
    """A validation finding enriched with review guidance."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    finding: WallOpeningValidationFinding
    severity: Severity
    description: str
    recommendation: str


class WallOpeningQualityReport(BaseModel):
    """Deterministic quality summary for one drawing page."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    page_number: int = Field(ge=1, le=20)
    opening_count: int = Field(ge=0, le=MAX_WALL_OPENING_VALIDATIONS)
    finding_count: int = Field(ge=0, le=MAX_WALL_OPENING_VALIDATIONS * 4)
    error_count: int = Field(ge=0)
    warning_count: int = Field(ge=0)
    info_count: int = Field(ge=0)
    review_status: ReviewStatus
    findings: tuple[WallOpeningQualityFinding, ...] = Field(
        max_length=MAX_WALL_OPENING_VALIDATIONS * 4
    )

    @model_validator(mode="after")
    def validate_summary(self):
        """Ensure summary fields agree with the returned findings."""

        if self.finding_count != len(self.findings):
            raise ValueError("Finding count must match findings.")

        counts = {
            "error": self.error_count,
            "warning": self.warning_count,
            "info": self.info_count,
        }

        for severity, count in counts.items():
            actual = sum(item.severity == severity for item in self.findings)
            if count != actual:
                raise ValueError("Severity counts must match findings.")

        expected_status = (
            "blocked" if self.error_count else "review_required" if self.warning_count else "clear"
        )

        if self.review_status != expected_status:
            raise ValueError("Review status must match severity counts.")

        return self


def _review_guidance(
    finding: WallOpeningValidationFinding,
) -> tuple[Severity, str, str]:
    """Return deterministic guidance for a supported issue."""

    guidance: dict[str, tuple[Severity, str, str]] = {
        "ambiguous_association": (
            "warning",
            "The opening matches multiple wall candidates.",
            "Review the drawing and identify the intended wall.",
        ),
        "unassociated_opening": (
            "warning",
            "The opening has no matching wall candidate.",
            "Check the opening location and wall detection results.",
        ),
        "insufficient_wall_end_clearance": (
            "warning",
            "The opening is too close to a wall endpoint.",
            "Review the opening position and required end clearance.",
        ),
        "overlapping_openings": (
            "error",
            "Opening candidates overlap on the same wall.",
            "Review the overlapping candidates for duplicates or "
            "incorrect geometry before proceeding.",
        ),
    }

    return guidance[finding.issue]


def build_wall_opening_quality_report(
    result: WallOpeningValidationResult,
) -> WallOpeningQualityReport:
    """Summarize validation findings without modifying geometry."""

    findings = []

    for finding in result.findings:
        severity, description, recommendation = _review_guidance(finding)

        findings.append(
            WallOpeningQualityFinding(
                finding=finding,
                severity=severity,
                description=description,
                recommendation=recommendation,
            )
        )

    error_count = sum(item.severity == "error" for item in findings)
    warning_count = sum(item.severity == "warning" for item in findings)
    info_count = sum(item.severity == "info" for item in findings)

    status: ReviewStatus = (
        "blocked" if error_count else "review_required" if warning_count else "clear"
    )

    return WallOpeningQualityReport(
        page_number=result.page_number,
        opening_count=result.opening_count,
        finding_count=len(findings),
        error_count=error_count,
        warning_count=warning_count,
        info_count=info_count,
        review_status=status,
        findings=tuple(findings),
    )
