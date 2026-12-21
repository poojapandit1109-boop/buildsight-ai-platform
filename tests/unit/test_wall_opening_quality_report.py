"""Tests for structured wall-opening quality reports."""

import pytest
from pydantic import ValidationError

from buildsight.ingestion.wall_opening_quality_report import (
    WallOpeningQualityReport,
    build_wall_opening_quality_report,
)
from buildsight.ingestion.wall_opening_validator import (
    WallOpeningValidationFinding,
    WallOpeningValidationResult,
)


def make_result(issues=()):
    findings = tuple(
        WallOpeningValidationFinding(
            opening_geometry_index=index,
            wall_candidate_index=0,
            issue=issue,
        )
        for index, issue in enumerate(issues)
    )

    return WallOpeningValidationResult(
        page_number=1,
        opening_count=len(findings),
        finding_count=len(findings),
        ambiguous_count=issues.count("ambiguous_association"),
        unassociated_count=issues.count("unassociated_opening"),
        insufficient_clearance_count=issues.count("insufficient_wall_end_clearance"),
        overlap_count=issues.count("overlapping_openings"),
        findings=findings,
    )


def test_empty_report_is_clear():
    report = build_wall_opening_quality_report(make_result())

    assert report.review_status == "clear"
    assert report.finding_count == 0
    assert report.error_count == 0
    assert report.warning_count == 0
    assert report.info_count == 0
    assert report.findings == ()


@pytest.mark.parametrize(
    "issue,severity,status",
    [
        ("ambiguous_association", "warning", "review_required"),
        ("unassociated_opening", "warning", "review_required"),
        (
            "insufficient_wall_end_clearance",
            "warning",
            "review_required",
        ),
        ("overlapping_openings", "error", "blocked"),
    ],
)
def test_issue_severity_and_guidance(issue, severity, status):
    result = make_result((issue,))
    report = build_wall_opening_quality_report(result)

    assert report.review_status == status
    assert report.finding_count == 1
    assert report.findings[0].severity == severity
    assert report.findings[0].description
    assert report.findings[0].recommendation
    assert report.findings[0].finding == result.findings[0]


def test_mixed_findings_prioritize_errors():
    result = make_result(
        (
            "ambiguous_association",
            "unassociated_opening",
            "insufficient_wall_end_clearance",
            "overlapping_openings",
        )
    )

    report = build_wall_opening_quality_report(result)

    assert report.review_status == "blocked"
    assert report.error_count == 1
    assert report.warning_count == 3
    assert report.info_count == 0
    assert report.finding_count == 4


def test_report_is_deterministic():
    result = make_result(("unassociated_opening",))

    assert build_wall_opening_quality_report(result) == build_wall_opening_quality_report(result)


def test_report_preserves_page_and_opening_count():
    result = make_result(("ambiguous_association",))

    report = build_wall_opening_quality_report(result)

    assert report.page_number == result.page_number
    assert report.opening_count == result.opening_count


def test_report_is_frozen():
    report = build_wall_opening_quality_report(make_result())

    with pytest.raises(ValidationError):
        report.error_count = 1


def test_rejects_inconsistent_summary():
    report = build_wall_opening_quality_report(make_result(("unassociated_opening",)))
    values = report.model_dump()
    values["warning_count"] = 0

    with pytest.raises(ValueError, match="Severity counts"):
        WallOpeningQualityReport(**values)


def test_rejects_inconsistent_review_status():
    report = build_wall_opening_quality_report(make_result(("overlapping_openings",)))
    values = report.model_dump()
    values["review_status"] = "clear"

    with pytest.raises(ValueError, match="Review status"):
        WallOpeningQualityReport(**values)


def test_report_preserves_related_geometry():
    finding = WallOpeningValidationFinding(
        opening_geometry_index=0,
        wall_candidate_index=2,
        issue="overlapping_openings",
        related_opening_geometry_indices=(1, 3),
        measured_value=12.5,
    )

    result = WallOpeningValidationResult(
        page_number=2,
        opening_count=1,
        finding_count=1,
        ambiguous_count=0,
        unassociated_count=0,
        insufficient_clearance_count=0,
        overlap_count=1,
        findings=(finding,),
    )

    report = build_wall_opening_quality_report(result)

    assert report.findings[0].finding == finding
    assert report.findings[0].finding.measured_value == 12.5
