from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from buildsight.digital_twin.comparison import (
    DigitalTwinComparisonReport,
    compare_digital_twin_snapshots,
)
from buildsight.digital_twin.navigation import (
    get_snapshot,
    get_snapshot_lineage,
)
from buildsight.digital_twin.version_history import (
    DigitalTwinMergeProvenance,
    DigitalTwinVersionHistory,
)


class DigitalTwinRecoveryPlan(BaseModel):
    """Immutable, non-executing recovery plan for a merge result."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    merge_result_snapshot_id: UUID
    merge_result_version: int = Field(ge=1)

    recovery_target_snapshot_id: UUID
    recovery_target_version: int = Field(ge=1)

    merge_provenance: DigitalTwinMergeProvenance
    comparison: DigitalTwinComparisonReport

    affected_element_ids: tuple[UUID, ...] = ()
    accepted_second_branch_element_ids: tuple[UUID, ...] = ()

    @model_validator(mode="after")
    def validate_recovery_plan(self):
        if self.merge_result_snapshot_id == self.recovery_target_snapshot_id:
            raise ValueError("Recovery target must differ from the merge result.")

        if self.comparison.previous_snapshot_id != self.recovery_target_snapshot_id:
            raise ValueError("Comparison previous snapshot must match the recovery target.")

        if self.comparison.current_snapshot_id != self.merge_result_snapshot_id:
            raise ValueError("Comparison current snapshot must match the merge result.")

        if self.comparison.previous_version != self.recovery_target_version:
            raise ValueError("Comparison previous version must match the recovery target.")

        if self.comparison.current_version != self.merge_result_version:
            raise ValueError("Comparison current version must match the merge result.")

        if self.merge_provenance.resulting_snapshot_id != self.merge_result_snapshot_id:
            raise ValueError("Merge provenance must describe the selected merge result.")

        if self.merge_provenance.resulting_version != self.merge_result_version:
            raise ValueError("Merge provenance version must match the merge result.")

        expected_accepted_ids = self.merge_provenance.accepted_second_branch_element_ids

        if self.accepted_second_branch_element_ids != expected_accepted_ids:
            raise ValueError("Accepted element IDs must match merge provenance.")

        expected_affected_ids = tuple(
            sorted(
                (
                    change.element_id
                    for group in (
                        self.comparison.added_elements,
                        self.comparison.removed_elements,
                        self.comparison.modified_elements,
                    )
                    for change in group
                ),
                key=str,
            )
        )

        if self.affected_element_ids != expected_affected_ids:
            raise ValueError("Affected element IDs must match the comparison report.")

        if len(self.affected_element_ids) != len(set(self.affected_element_ids)):
            raise ValueError("Affected element IDs must be unique.")

        return self


def plan_digital_twin_merge_recovery(
    history: DigitalTwinVersionHistory,
    merge_result_snapshot_id: UUID,
    recovery_target_snapshot_id: UUID,
) -> DigitalTwinRecoveryPlan:
    """Plan recovery to an ancestor snapshot without changing version history.

    The selected merge result must have a merge provenance record.
    The recovery target must be an ancestor of that result in the
    existing single-parent snapshot lineage.

    The comparison describes all differences between the recovery
    target and merge result. It is not limited to changes introduced
    by the second branch alone. No rollback or snapshot mutation occurs.
    """

    if not isinstance(history, DigitalTwinVersionHistory):
        raise TypeError("history must be a DigitalTwinVersionHistory instance.")

    if not isinstance(merge_result_snapshot_id, UUID):
        raise TypeError("merge_result_snapshot_id must be a UUID instance.")

    if not isinstance(recovery_target_snapshot_id, UUID):
        raise TypeError("recovery_target_snapshot_id must be a UUID instance.")

    merge_result = get_snapshot(history, merge_result_snapshot_id)
    recovery_target = get_snapshot(history, recovery_target_snapshot_id)

    provenance_records = tuple(
        record
        for record in history.merge_records
        if record.resulting_snapshot_id == merge_result_snapshot_id
    )

    if not provenance_records:
        raise ValueError("Selected merge result has no merge provenance record.")

    if len(provenance_records) != 1:
        raise ValueError("Selected merge result must have exactly one provenance record.")

    lineage = get_snapshot_lineage(history, merge_result_snapshot_id)
    ancestor_ids = {snapshot.snapshot_id for snapshot in lineage[:-1]}

    if recovery_target_snapshot_id not in ancestor_ids:
        raise ValueError("Recovery target must be an ancestor of the selected merge result.")

    provenance = provenance_records[0]

    comparison = compare_digital_twin_snapshots(
        recovery_target,
        merge_result,
    )

    affected_ids = tuple(
        sorted(
            (
                change.element_id
                for group in (
                    comparison.added_elements,
                    comparison.removed_elements,
                    comparison.modified_elements,
                )
                for change in group
            ),
            key=str,
        )
    )

    return DigitalTwinRecoveryPlan(
        merge_result_snapshot_id=merge_result.snapshot_id,
        merge_result_version=merge_result.version,
        recovery_target_snapshot_id=recovery_target.snapshot_id,
        recovery_target_version=recovery_target.version,
        merge_provenance=provenance,
        comparison=comparison,
        affected_element_ids=affected_ids,
        accepted_second_branch_element_ids=(provenance.accepted_second_branch_element_ids),
    )
