from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel, ConfigDict

from buildsight.digital_twin.building_spatial_validation import (
    validate_building_spatial,
)
from buildsight.digital_twin.merge_planning import (
    DigitalTwinBranchMergePlan,
    plan_digital_twin_branch_merge,
)
from buildsight.digital_twin.navigation import get_snapshot
from buildsight.digital_twin.snapshot import (
    DigitalTwinSnapshot,
    create_digital_twin_snapshot,
)
from buildsight.digital_twin.version_history import (
    DigitalTwinMergeProvenance,
    DigitalTwinSnapshotHistoryEntry,
    DigitalTwinVersionHistory,
    create_digital_twin_version_history,
)
from buildsight.geometry.model_3d import BuildingModel3D


class DigitalTwinBranchMergeResult(BaseModel):
    """Result of a controlled merge into a single-parent history."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    plan: DigitalTwinBranchMergePlan
    merged_snapshot: DigitalTwinSnapshot
    history: DigitalTwinVersionHistory


def execute_digital_twin_branch_merge(
    history: DigitalTwinVersionHistory,
    first_snapshot_id: UUID,
    second_snapshot_id: UUID,
    *,
    version: int,
) -> DigitalTwinBranchMergeResult:
    """Merge compatible element changes without modifying source history.

    The first snapshot is the parent of the new snapshot. Both source
    identities are retained in the result's merge plan.
    """
    plan = plan_digital_twin_branch_merge(
        history,
        first_snapshot_id,
        second_snapshot_id,
    )

    if plan.requires_manual_review:
        raise ValueError("Merge requires manual review before execution.")

    if isinstance(version, bool) or not isinstance(version, int):
        raise TypeError("version must be an integer.")

    highest_version = max(entry.snapshot.version for entry in history.entries)

    if version <= highest_version or version > 1_000_000_000:
        raise ValueError("version must exceed all existing versions and be valid.")

    first = get_snapshot(history, first_snapshot_id)
    second = get_snapshot(history, second_snapshot_id)

    first_elements = {element.element_id: element for element in first.building_model.elements}
    second_elements = {element.element_id: element for element in second.building_model.elements}

    merged_elements = dict(first_elements)

    for element_id in plan.second_branch_only_element_ids:
        if element_id in second_elements:
            merged_elements[element_id] = second_elements[element_id]
        else:
            merged_elements.pop(element_id, None)

    element_changes = merged_elements != first_elements

    if element_changes and first.estimation_report is not None:
        raise ValueError("Merge requires a new estimation report.")

    model = BuildingModel3D(
        model_id=first.building_model.model_id,
        name=first.building_model.name,
        unit=first.building_model.unit,
        elements=tuple(merged_elements.values()),
    )

    spatial_report = validate_building_spatial(
        model,
        first.spatial_validation_report.building_bounds,
        first.spatial_validation_report.tolerance,
    )

    snapshot = create_digital_twin_snapshot(
        model,
        spatial_report,
        first.estimation_report if not element_changes else None,
        version=version,
    )

    entry = DigitalTwinSnapshotHistoryEntry(
        snapshot=snapshot,
        parent_snapshot_id=first.snapshot_id,
    )

    provenance = DigitalTwinMergeProvenance(
        common_ancestor_snapshot_id=plan.divergence.common_ancestor_snapshot_id,
        common_ancestor_version=get_snapshot(
            history, plan.divergence.common_ancestor_snapshot_id
        ).version,
        first_source_snapshot_id=plan.divergence.first_snapshot_id,
        first_source_version=get_snapshot(history, plan.divergence.first_snapshot_id).version,
        second_source_snapshot_id=plan.divergence.second_snapshot_id,
        second_source_version=get_snapshot(history, plan.divergence.second_snapshot_id).version,
        resulting_snapshot_id=snapshot.snapshot_id,
        resulting_version=snapshot.version,
        accepted_second_branch_element_ids=plan.second_branch_only_element_ids,
    )

    updated_history = create_digital_twin_version_history(
        (*history.entries, entry),
        (*history.merge_records, provenance),
    )

    return DigitalTwinBranchMergeResult(
        plan=plan,
        merged_snapshot=snapshot,
        history=updated_history,
    )
