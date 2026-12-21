"""Tests for deterministic wall-opening correction planning."""

import pytest
from pydantic import ValidationError

from buildsight.ingestion.wall_opening_correction_planner import (
    WallOpeningCorrectionAction,
    WallOpeningCorrectionPlan,
    build_wall_opening_correction_plan,
)
from buildsight.ingestion.wall_opening_quality_report import (
    build_wall_opening_quality_report,
)
from buildsight.ingestion.wall_opening_validator import (
    WallOpeningValidationFinding,
    WallOpeningValidationResult,
)


def make_report(issues=()):
    findings = tuple(
        WallOpeningValidationFinding(
            opening_geometry_index=index,
            wall_candidate_index=2,
            issue=issue,
            related_opening_geometry_indices=(4, 5),
            measured_value=12.5,
        )
        for index, issue in enumerate(issues)
    )

    result = WallOpeningValidationResult(
        page_number=2,
        opening_count=len(findings),
        finding_count=len(findings),
        ambiguous_count=issues.count("ambiguous_association"),
        unassociated_count=issues.count("unassociated_opening"),
        insufficient_clearance_count=issues.count("insufficient_wall_end_clearance"),
        overlap_count=issues.count("overlapping_openings"),
        findings=findings,
    )
    return build_wall_opening_quality_report(result)


def test_empty_report_produces_no_actions():
    plan = build_wall_opening_correction_plan(make_report())

    assert plan.status == "no_actions"
    assert plan.action_count == 0
    assert plan.actions == ()
    assert plan.blocking_count == 0


@pytest.mark.parametrize(
    "issue,action_type,status",
    [
        ("overlapping_openings", "resolve_overlap", "blocked"),
        ("ambiguous_association", "resolve_wall_association", "review_required"),
        ("unassociated_opening", "identify_intended_wall", "review_required"),
        (
            "insufficient_wall_end_clearance",
            "review_opening_position",
            "review_required",
        ),
    ],
)
def test_issue_mapping(issue, action_type, status):
    plan = build_wall_opening_correction_plan(make_report((issue,)))

    assert plan.status == status
    assert plan.action_count == 1
    assert plan.actions[0].action_type == action_type
    assert plan.actions[0].source_finding_index == 0


def test_blocking_actions_come_first():
    report = make_report(
        (
            "ambiguous_association",
            "overlapping_openings",
            "unassociated_opening",
            "overlapping_openings",
        )
    )
    plan = build_wall_opening_correction_plan(report)

    assert plan.status == "blocked"
    assert plan.blocking_count == 2
    assert plan.warning_count == 2
    assert plan.info_count == 0
    assert [a.source_finding_index for a in plan.actions] == [1, 3, 0, 2]


def test_preserves_references_and_guidance():
    report = make_report(("overlapping_openings",))
    plan = build_wall_opening_correction_plan(report)
    action = plan.actions[0]

    assert plan.page_number == report.page_number
    assert plan.opening_count == report.opening_count
    assert action.quality_finding == report.findings[0]
    assert action.quality_finding.finding.wall_candidate_index == 2
    assert action.quality_finding.finding.related_opening_geometry_indices == (4, 5)
    assert action.quality_finding.finding.measured_value == 12.5
    assert action.quality_finding.recommendation


def test_planning_is_deterministic_and_does_not_modify_report():
    report = make_report(("unassociated_opening", "overlapping_openings"))
    original = report.model_dump()

    first = build_wall_opening_correction_plan(report)
    second = build_wall_opening_correction_plan(report)

    assert first == second
    assert report.model_dump() == original


def test_plan_and_actions_are_frozen():
    plan = build_wall_opening_correction_plan(make_report(("overlapping_openings",)))

    with pytest.raises(ValidationError):
        plan.status = "no_actions"

    with pytest.raises(ValidationError):
        plan.actions[0].action_type = "identify_intended_wall"


def test_rejects_inconsistent_counts():
    plan = build_wall_opening_correction_plan(make_report(("overlapping_openings",)))
    values = plan.model_dump()
    values["blocking_count"] = 0

    with pytest.raises(ValidationError, match="Severity counts"):
        WallOpeningCorrectionPlan(**values)


def test_rejects_inconsistent_status():
    plan = build_wall_opening_correction_plan(make_report(("overlapping_openings",)))
    values = plan.model_dump()
    values["status"] = "no_actions"

    with pytest.raises(ValidationError, match="Plan status"):
        WallOpeningCorrectionPlan(**values)


def test_rejects_incorrect_action_type():
    plan = build_wall_opening_correction_plan(make_report(("overlapping_openings",)))
    values = plan.actions[0].model_dump()
    values["action_type"] = "identify_intended_wall"

    with pytest.raises(ValidationError, match="Action type"):
        WallOpeningCorrectionAction(**values)


def test_rejects_duplicate_source_indices():
    plan = build_wall_opening_correction_plan(
        make_report(("ambiguous_association", "unassociated_opening"))
    )
    values = plan.model_dump()
    values["actions"][1]["source_finding_index"] = 0

    with pytest.raises(ValidationError, match="Source finding indices"):
        WallOpeningCorrectionPlan(**values)


def test_rejects_incorrect_priority_order():
    plan = build_wall_opening_correction_plan(
        make_report(("ambiguous_association", "overlapping_openings"))
    )
    values = plan.model_dump()
    values["actions"] = tuple(reversed(values["actions"]))

    with pytest.raises(ValidationError, match="Actions must follow"):
        WallOpeningCorrectionPlan(**values)
