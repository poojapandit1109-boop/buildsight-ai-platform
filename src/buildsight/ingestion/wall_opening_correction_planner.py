"""Deterministic, review-only correction planning for wall openings."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from buildsight.ingestion.wall_opening_quality_report import (
    WallOpeningQualityFinding,
    WallOpeningQualityReport,
)
from buildsight.ingestion.wall_opening_validator import (
    MAX_WALL_OPENING_VALIDATIONS,
)

CorrectionActionType = Literal[
    "resolve_overlap",
    "resolve_wall_association",
    "identify_intended_wall",
    "review_opening_position",
]

PlanStatus = Literal["no_actions", "review_required", "blocked"]

MAX_CORRECTION_ACTIONS = MAX_WALL_OPENING_VALIDATIONS * 4

_ACTION_TYPES: dict[str, CorrectionActionType] = {
    "overlapping_openings": "resolve_overlap",
    "ambiguous_association": "resolve_wall_association",
    "unassociated_opening": "identify_intended_wall",
    "insufficient_wall_end_clearance": "review_opening_position",
}

_PRIORITY = {"error": 0, "warning": 1, "info": 2}


class WallOpeningCorrectionAction(BaseModel):
    """One proposed review action; never modifies geometry."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    source_finding_index: int = Field(ge=0, lt=MAX_CORRECTION_ACTIONS)
    action_type: CorrectionActionType
    quality_finding: WallOpeningQualityFinding

    @model_validator(mode="after")
    def validate_action_type(self):
        expected = _ACTION_TYPES[self.quality_finding.finding.issue]
        if self.action_type != expected:
            raise ValueError("Action type must match the source issue.")
        return self


class WallOpeningCorrectionPlan(BaseModel):
    """Ordered correction actions for one drawing page."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    page_number: int = Field(ge=1, le=20)
    opening_count: int = Field(ge=0, le=MAX_WALL_OPENING_VALIDATIONS)
    action_count: int = Field(ge=0, le=MAX_CORRECTION_ACTIONS)
    blocking_count: int = Field(ge=0)
    warning_count: int = Field(ge=0)
    info_count: int = Field(ge=0)
    status: PlanStatus
    actions: tuple[WallOpeningCorrectionAction, ...] = Field(max_length=MAX_CORRECTION_ACTIONS)

    @model_validator(mode="after")
    def validate_plan(self):
        if self.action_count != len(self.actions):
            raise ValueError("Action count must match actions.")

        severities = [action.quality_finding.severity for action in self.actions]
        if (
            self.blocking_count != severities.count("error")
            or self.warning_count != severities.count("warning")
            or self.info_count != severities.count("info")
        ):
            raise ValueError("Severity counts must match actions.")

        expected_status = (
            "blocked"
            if self.blocking_count
            else "review_required"
            if self.warning_count
            else "no_actions"
            if not self.actions
            else "review_required"
        )
        if self.status != expected_status:
            raise ValueError("Plan status must match actions.")

        indices = [action.source_finding_index for action in self.actions]
        if sorted(indices) != list(range(self.action_count)):
            raise ValueError("Source finding indices must be unique and complete.")

        order = [
            (_PRIORITY[action.quality_finding.severity], action.source_finding_index)
            for action in self.actions
        ]
        if order != sorted(order):
            raise ValueError("Actions must follow severity and source order.")

        return self


def build_wall_opening_correction_plan(
    report: WallOpeningQualityReport,
) -> WallOpeningCorrectionPlan:
    """Create review actions in stable severity order without changing geometry."""

    actions = tuple(
        WallOpeningCorrectionAction(
            source_finding_index=index,
            action_type=_ACTION_TYPES[item.finding.issue],
            quality_finding=item,
        )
        for index, item in sorted(
            enumerate(report.findings),
            key=lambda pair: (_PRIORITY[pair[1].severity], pair[0]),
        )
    )

    blocking_count = sum(a.quality_finding.severity == "error" for a in actions)
    warning_count = sum(a.quality_finding.severity == "warning" for a in actions)
    info_count = sum(a.quality_finding.severity == "info" for a in actions)

    status: PlanStatus = (
        "blocked" if blocking_count else "review_required" if actions else "no_actions"
    )

    return WallOpeningCorrectionPlan(
        page_number=report.page_number,
        opening_count=report.opening_count,
        action_count=len(actions),
        blocking_count=blocking_count,
        warning_count=warning_count,
        info_count=info_count,
        status=status,
        actions=actions,
    )
