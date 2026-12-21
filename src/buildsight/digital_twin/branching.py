from __future__ import annotations

from uuid import UUID

from buildsight.digital_twin.snapshot import create_digital_twin_snapshot
from buildsight.digital_twin.version_history import (
    DigitalTwinSnapshotHistoryEntry,
    DigitalTwinVersionHistory,
    create_digital_twin_version_history,
)

MAX_SNAPSHOT_VERSION = 1_000_000_000


def fork_digital_twin_snapshot(
    history: DigitalTwinVersionHistory,
    snapshot_id: UUID,
    *,
    version: int,
) -> DigitalTwinVersionHistory:
    """Create a new immutable history with a fork from an existing snapshot.

    The source snapshot and all existing history entries remain unchanged.
    The new snapshot becomes a child of the selected source snapshot.
    """

    if not isinstance(history, DigitalTwinVersionHistory):
        raise TypeError("history must be a DigitalTwinVersionHistory instance.")

    if not isinstance(snapshot_id, UUID):
        raise TypeError("snapshot_id must be a UUID instance.")

    if isinstance(version, bool) or not isinstance(version, int):
        raise TypeError("version must be an integer.")

    entries_by_id = {entry.snapshot.snapshot_id: entry for entry in history.entries}
    source_entry = entries_by_id.get(snapshot_id)

    if source_entry is None:
        raise KeyError(f"Snapshot {snapshot_id} was not found in version history.")

    highest_existing_version = max(entry.snapshot.version for entry in history.entries)

    if version <= highest_existing_version or version > MAX_SNAPSHOT_VERSION:
        raise ValueError(
            "version must be greater than the highest existing version "
            f"and no greater than {MAX_SNAPSHOT_VERSION}."
        )

    source_snapshot = source_entry.snapshot

    forked_snapshot = create_digital_twin_snapshot(
        building_model=source_snapshot.building_model,
        spatial_validation_report=source_snapshot.spatial_validation_report,
        estimation_report=source_snapshot.estimation_report,
        version=version,
    )

    forked_entry = DigitalTwinSnapshotHistoryEntry(
        snapshot=forked_snapshot,
        parent_snapshot_id=source_snapshot.snapshot_id,
    )

    return create_digital_twin_version_history((*history.entries, forked_entry))
