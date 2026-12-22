from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel, ConfigDict

from buildsight.digital_twin.branch_analysis import (
    DigitalTwinBranchDivergenceReport,
    analyze_digital_twin_branch_divergence,
)
from buildsight.digital_twin.version_history import DigitalTwinVersionHistory


class DigitalTwinBranchMergePlan(BaseModel):
    """Immutable element-level merge plan derived from branch divergence."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    divergence: DigitalTwinBranchDivergenceReport

    @property
    def first_branch_only_element_ids(self) -> tuple[UUID, ...]:
        return self.divergence.first_branch_only_element_ids

    @property
    def second_branch_only_element_ids(self) -> tuple[UUID, ...]:
        return self.divergence.second_branch_only_element_ids

    @property
    def convergent_element_ids(self) -> tuple[UUID, ...]:
        return self.divergence.convergent_element_ids

    @property
    def conflicting_element_ids(self) -> tuple[UUID, ...]:
        return self.divergence.conflicting_element_ids

    @property
    def has_element_conflicts(self) -> bool:
        return bool(self.conflicting_element_ids)

    @property
    def requires_non_element_review(self) -> bool:
        comparisons = (
            self.divergence.first_branch_comparison,
            self.divergence.second_branch_comparison,
        )

        return any(
            comparison is not None
            and (
                comparison.building_metadata_changed
                or comparison.spatial_validation_changed
                or comparison.estimation_report_changed
            )
            for comparison in comparisons
        )

    @property
    def requires_manual_review(self) -> bool:
        return self.has_element_conflicts or self.requires_non_element_review



def plan_digital_twin_branch_merge(
    history: DigitalTwinVersionHistory,
    first_snapshot_id: UUID,
    second_snapshot_id: UUID,
) -> DigitalTwinBranchMergePlan:
    """Plan an element-level merge without modifying the history.

    Conflicting elements and non-element changes require manual review.
    No snapshots are created and no changes are applied.
    """
    divergence = analyze_digital_twin_branch_divergence(
        history,
        first_snapshot_id,
        second_snapshot_id,
    )

    return DigitalTwinBranchMergePlan(divergence=divergence)
