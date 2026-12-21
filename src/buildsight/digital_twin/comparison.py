from __future__ import annotations

from enum import StrEnum
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from buildsight.digital_twin.snapshot import DigitalTwinSnapshot
from buildsight.geometry.model_3d import BuildingElement3D


class DigitalTwinElementChangeType(StrEnum):
    """Stable classification for a building element change."""

    ADDED = "added"
    REMOVED = "removed"
    MODIFIED = "modified"


class DigitalTwinElementChange(BaseModel):
    """Immutable before-and-after record for one changed element."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    element_id: UUID
    change_type: DigitalTwinElementChangeType
    previous_element: BuildingElement3D | None = None
    current_element: BuildingElement3D | None = None

    @model_validator(mode="after")
    def validate_change_consistency(self):
        if self.change_type == DigitalTwinElementChangeType.ADDED:
            if self.previous_element is not None or self.current_element is None:
                raise ValueError("Added elements require only a current element.")

        elif self.change_type == DigitalTwinElementChangeType.REMOVED:
            if self.previous_element is None or self.current_element is not None:
                raise ValueError("Removed elements require only a previous element.")

        elif self.change_type == DigitalTwinElementChangeType.MODIFIED:
            if self.previous_element is None or self.current_element is None:
                raise ValueError("Modified elements require both element versions.")

            if self.previous_element == self.current_element:
                raise ValueError("Modified elements must contain different values.")

        for element in (self.previous_element, self.current_element):
            if element is not None and element.element_id != self.element_id:
                raise ValueError("Changed element IDs must match the record identity.")

        return self


class DigitalTwinComparisonReport(BaseModel):
    """Immutable comparison result between two snapshots of one building."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    model_id: UUID
    previous_snapshot_id: UUID
    current_snapshot_id: UUID
    previous_version: int = Field(ge=1)
    current_version: int = Field(ge=1)

    added_elements: tuple[DigitalTwinElementChange, ...] = ()
    removed_elements: tuple[DigitalTwinElementChange, ...] = ()
    modified_elements: tuple[DigitalTwinElementChange, ...] = ()

    building_metadata_changed: bool
    spatial_validation_changed: bool
    estimation_report_changed: bool

    @model_validator(mode="after")
    def validate_change_groups(self):
        groups = (
            (self.added_elements, DigitalTwinElementChangeType.ADDED),
            (self.removed_elements, DigitalTwinElementChangeType.REMOVED),
            (self.modified_elements, DigitalTwinElementChangeType.MODIFIED),
        )

        all_ids = []

        for changes, expected_type in groups:
            for change in changes:
                if change.change_type != expected_type:
                    raise ValueError(
                        f"Change group contains an unexpected type: {expected_type.value}."
                    )
                all_ids.append(change.element_id)

        if len(all_ids) != len(set(all_ids)):
            raise ValueError("An element may appear only once in a comparison report.")

        if self.previous_snapshot_id == self.current_snapshot_id:
            raise ValueError("Compared snapshots must have different snapshot IDs.")

        return self


def compare_digital_twin_snapshots(
    previous: DigitalTwinSnapshot,
    current: DigitalTwinSnapshot,
) -> DigitalTwinComparisonReport:
    """Compare two immutable snapshots without modifying either snapshot."""

    if not isinstance(previous, DigitalTwinSnapshot):
        raise TypeError("previous must be a DigitalTwinSnapshot instance.")

    if not isinstance(current, DigitalTwinSnapshot):
        raise TypeError("current must be a DigitalTwinSnapshot instance.")

    previous_model = previous.building_model
    current_model = current.building_model

    if previous_model.model_id != current_model.model_id:
        raise ValueError("Snapshots must belong to the same building model.")

    previous_elements = {element.element_id: element for element in previous_model.elements}
    current_elements = {element.element_id: element for element in current_model.elements}

    previous_ids = set(previous_elements)
    current_ids = set(current_elements)

    added = tuple(
        DigitalTwinElementChange(
            element_id=element_id,
            change_type=DigitalTwinElementChangeType.ADDED,
            current_element=current_elements[element_id],
        )
        for element_id in sorted(current_ids - previous_ids, key=str)
    )

    removed = tuple(
        DigitalTwinElementChange(
            element_id=element_id,
            change_type=DigitalTwinElementChangeType.REMOVED,
            previous_element=previous_elements[element_id],
        )
        for element_id in sorted(previous_ids - current_ids, key=str)
    )

    modified = tuple(
        DigitalTwinElementChange(
            element_id=element_id,
            change_type=DigitalTwinElementChangeType.MODIFIED,
            previous_element=previous_elements[element_id],
            current_element=current_elements[element_id],
        )
        for element_id in sorted(previous_ids & current_ids, key=str)
        if previous_elements[element_id] != current_elements[element_id]
    )

    return DigitalTwinComparisonReport(
        model_id=previous_model.model_id,
        previous_snapshot_id=previous.snapshot_id,
        current_snapshot_id=current.snapshot_id,
        previous_version=previous.version,
        current_version=current.version,
        added_elements=added,
        removed_elements=removed,
        modified_elements=modified,
        building_metadata_changed=(
            previous_model.name != current_model.name or previous_model.unit != current_model.unit
        ),
        spatial_validation_changed=(
            previous.spatial_validation_report != current.spatial_validation_report
        ),
        estimation_report_changed=(previous.estimation_report != current.estimation_report),
    )
