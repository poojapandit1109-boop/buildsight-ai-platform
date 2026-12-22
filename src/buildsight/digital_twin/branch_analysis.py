from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from buildsight.digital_twin.comparison import (
    DigitalTwinComparisonReport,
    compare_digital_twin_snapshots,
)
from buildsight.digital_twin.navigation import get_snapshot_lineage
from buildsight.digital_twin.snapshot import DigitalTwinSnapshot
from buildsight.digital_twin.version_history import DigitalTwinVersionHistory


class DigitalTwinBranchDivergenceReport(BaseModel):
    """Immutable analysis of two snapshots relative to their common ancestor."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    model_id: UUID

    common_ancestor_snapshot_id: UUID
    common_ancestor_version: int = Field(ge=1)

    first_snapshot_id: UUID
    first_version: int = Field(ge=1)

    second_snapshot_id: UUID
    second_version: int = Field(ge=1)

    first_branch_comparison: DigitalTwinComparisonReport | None
    second_branch_comparison: DigitalTwinComparisonReport | None

    first_branch_only_element_ids: tuple[UUID, ...] = ()
    second_branch_only_element_ids: tuple[UUID, ...] = ()
    convergent_element_ids: tuple[UUID, ...] = ()
    conflicting_element_ids: tuple[UUID, ...] = ()

    @model_validator(mode="after")
    def validate_divergence_report(self):
        if self.first_snapshot_id == self.second_snapshot_id:
            raise ValueError("Compared branch snapshots must have different IDs.")

        comparisons = (
            (
                self.first_branch_comparison,
                self.first_snapshot_id,
                self.first_version,
            ),
            (
                self.second_branch_comparison,
                self.second_snapshot_id,
                self.second_version,
            ),
        )

        for comparison, snapshot_id, version in comparisons:
            if comparison is None:
                if snapshot_id != self.common_ancestor_snapshot_id:
                    raise ValueError(
                        "A missing branch comparison is valid only when "
                        "that branch snapshot is the common ancestor."
                    )
                continue

            if comparison.model_id != self.model_id:
                raise ValueError("Branch comparison model IDs must match.")

            if comparison.previous_snapshot_id != self.common_ancestor_snapshot_id:
                raise ValueError("Branch comparison must start at the common ancestor.")

            if comparison.previous_version != self.common_ancestor_version:
                raise ValueError(
                    "Branch comparison starting version must match the common ancestor."
                )

            if comparison.current_snapshot_id != snapshot_id:
                raise ValueError("Branch comparison must end at its selected snapshot.")

            if comparison.current_version != version:
                raise ValueError("Branch comparison version does not match its snapshot.")

        groups = (
            self.first_branch_only_element_ids,
            self.second_branch_only_element_ids,
            self.convergent_element_ids,
            self.conflicting_element_ids,
        )

        all_ids = [element_id for group in groups for element_id in group]

        if len(all_ids) != len(set(all_ids)):
            raise ValueError("Element classifications must be unique and disjoint.")

        for group in groups:
            if group != tuple(sorted(group, key=str)):
                raise ValueError("Element classification tuples must be sorted.")

        def final_states(comparison):
            if comparison is None:
                return {}

            changes = (
                comparison.added_elements
                + comparison.removed_elements
                + comparison.modified_elements
            )
            return {change.element_id: change.current_element for change in changes}

        first_states = final_states(self.first_branch_comparison)
        second_states = final_states(self.second_branch_comparison)

        first_changed = set(first_states)
        second_changed = set(second_states)

        expected_first_only = first_changed - second_changed
        expected_second_only = second_changed - first_changed

        expected_convergent = {
            element_id
            for element_id in first_changed & second_changed
            if first_states[element_id] == second_states[element_id]
        }

        expected_conflicting = (first_changed & second_changed) - expected_convergent

        expected_groups = (
            tuple(sorted(expected_first_only, key=str)),
            tuple(sorted(expected_second_only, key=str)),
            tuple(sorted(expected_convergent, key=str)),
            tuple(sorted(expected_conflicting, key=str)),
        )

        if groups != expected_groups:
            raise ValueError("Element classifications do not match branch comparison changes.")

        return self


def _validate_history(history: DigitalTwinVersionHistory) -> None:
    if not isinstance(history, DigitalTwinVersionHistory):
        raise TypeError("history must be a DigitalTwinVersionHistory instance.")


def _validate_snapshot_id(snapshot_id: UUID, argument_name: str) -> None:
    if not isinstance(snapshot_id, UUID):
        raise TypeError(f"{argument_name} must be a UUID instance.")


def _elements_by_id(snapshot) -> dict[UUID, object]:
    return {element.element_id: element for element in snapshot.building_model.elements}


def _find_common_snapshot(
    first_lineage: tuple[DigitalTwinSnapshot, ...],
    second_lineage: tuple[DigitalTwinSnapshot, ...],
) -> DigitalTwinSnapshot:
    second_ids = {snapshot.snapshot_id for snapshot in second_lineage}

    common_snapshots = [
        snapshot for snapshot in first_lineage if snapshot.snapshot_id in second_ids
    ]

    if not common_snapshots:
        raise ValueError("Selected snapshots do not have a common ancestor.")

    return common_snapshots[-1]


def find_common_ancestor(
    history: DigitalTwinVersionHistory,
    first_snapshot_id: UUID,
    second_snapshot_id: UUID,
) -> DigitalTwinSnapshot:
    """Find the nearest shared ancestor of two snapshots.

    The returned snapshot is the deepest shared node in their ancestry paths.
    A snapshot is considered its own ancestor.
    """

    _validate_history(history)
    _validate_snapshot_id(first_snapshot_id, "first_snapshot_id")
    _validate_snapshot_id(second_snapshot_id, "second_snapshot_id")

    first_lineage = get_snapshot_lineage(
        history,
        first_snapshot_id,
    )
    second_lineage = get_snapshot_lineage(
        history,
        second_snapshot_id,
    )

    return _find_common_snapshot(first_lineage, second_lineage)


def analyze_digital_twin_branch_divergence(
    history: DigitalTwinVersionHistory,
    first_snapshot_id: UUID,
    second_snapshot_id: UUID,
) -> DigitalTwinBranchDivergenceReport:
    """Analyze changes made by two branches relative to their common ancestor."""

    _validate_history(history)
    _validate_snapshot_id(first_snapshot_id, "first_snapshot_id")
    _validate_snapshot_id(second_snapshot_id, "second_snapshot_id")

    if first_snapshot_id == second_snapshot_id:
        raise ValueError("Compared branch snapshots must have different IDs.")

    first_lineage = get_snapshot_lineage(
        history,
        first_snapshot_id,
    )
    second_lineage = get_snapshot_lineage(
        history,
        second_snapshot_id,
    )

    ancestor = _find_common_snapshot(
        first_lineage,
        second_lineage,
    )

    first_snapshot = first_lineage[-1]
    second_snapshot = second_lineage[-1]

    first_comparison = (
        None
        if first_snapshot.snapshot_id == ancestor.snapshot_id
        else compare_digital_twin_snapshots(
            ancestor,
            first_snapshot,
        )
    )

    second_comparison = (
        None
        if second_snapshot.snapshot_id == ancestor.snapshot_id
        else compare_digital_twin_snapshots(
            ancestor,
            second_snapshot,
        )
    )

    ancestor_elements = _elements_by_id(ancestor)
    first_elements = _elements_by_id(first_snapshot)
    second_elements = _elements_by_id(second_snapshot)

    all_element_ids = set(ancestor_elements) | set(first_elements) | set(second_elements)

    first_only = []
    second_only = []
    convergent = []
    conflicting = []

    for element_id in sorted(all_element_ids, key=str):
        ancestor_state = ancestor_elements.get(element_id)
        first_state = first_elements.get(element_id)
        second_state = second_elements.get(element_id)

        first_changed = first_state != ancestor_state
        second_changed = second_state != ancestor_state

        if first_changed and not second_changed:
            first_only.append(element_id)

        elif second_changed and not first_changed:
            second_only.append(element_id)

        elif first_changed and second_changed:
            if first_state == second_state:
                convergent.append(element_id)
            else:
                conflicting.append(element_id)

    return DigitalTwinBranchDivergenceReport(
        model_id=history.model_id,
        common_ancestor_snapshot_id=ancestor.snapshot_id,
        common_ancestor_version=ancestor.version,
        first_snapshot_id=first_snapshot.snapshot_id,
        first_version=first_snapshot.version,
        second_snapshot_id=second_snapshot.snapshot_id,
        second_version=second_snapshot.version,
        first_branch_comparison=first_comparison,
        second_branch_comparison=second_comparison,
        first_branch_only_element_ids=tuple(first_only),
        second_branch_only_element_ids=tuple(second_only),
        convergent_element_ids=tuple(convergent),
        conflicting_element_ids=tuple(conflicting),
    )
