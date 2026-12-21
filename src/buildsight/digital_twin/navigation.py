from __future__ import annotations

from uuid import UUID

from buildsight.digital_twin.snapshot import DigitalTwinSnapshot
from buildsight.digital_twin.version_history import (
    DigitalTwinSnapshotHistoryEntry,
    DigitalTwinVersionHistory,
)


def _validate_history(history: DigitalTwinVersionHistory) -> None:
    if not isinstance(history, DigitalTwinVersionHistory):
        raise TypeError("history must be a DigitalTwinVersionHistory instance.")


def _validate_snapshot_id(snapshot_id: UUID) -> None:
    if not isinstance(snapshot_id, UUID):
        raise TypeError("snapshot_id must be a UUID instance.")


def _entries_by_id(
    history: DigitalTwinVersionHistory,
) -> dict[UUID, DigitalTwinSnapshotHistoryEntry]:
    return {entry.snapshot.snapshot_id: entry for entry in history.entries}


def _get_entry(
    history: DigitalTwinVersionHistory,
    snapshot_id: UUID,
) -> DigitalTwinSnapshotHistoryEntry:
    entry = _entries_by_id(history).get(snapshot_id)

    if entry is None:
        raise KeyError(f"Snapshot {snapshot_id} was not found in version history.")

    return entry


def get_snapshot(
    history: DigitalTwinVersionHistory,
    snapshot_id: UUID,
) -> DigitalTwinSnapshot:
    """Retrieve one snapshot by its unique ID."""

    _validate_history(history)
    _validate_snapshot_id(snapshot_id)

    return _get_entry(history, snapshot_id).snapshot


def get_root_snapshot(
    history: DigitalTwinVersionHistory,
) -> DigitalTwinSnapshot:
    """Return the unique root snapshot of a version history."""

    _validate_history(history)

    for entry in history.entries:
        if entry.parent_snapshot_id is None:
            return entry.snapshot

    raise ValueError("Version history does not contain a root snapshot.")


def get_parent_snapshot(
    history: DigitalTwinVersionHistory,
    snapshot_id: UUID,
) -> DigitalTwinSnapshot | None:
    """Return the immediate parent, or None for the root snapshot."""

    _validate_history(history)
    _validate_snapshot_id(snapshot_id)

    entry = _get_entry(history, snapshot_id)

    if entry.parent_snapshot_id is None:
        return None

    return _get_entry(history, entry.parent_snapshot_id).snapshot


def get_child_snapshots(
    history: DigitalTwinVersionHistory,
    snapshot_id: UUID,
) -> tuple[DigitalTwinSnapshot, ...]:
    """Return direct children ordered by ascending snapshot version."""

    _validate_history(history)
    _validate_snapshot_id(snapshot_id)

    _get_entry(history, snapshot_id)

    children = [
        entry.snapshot for entry in history.entries if entry.parent_snapshot_id == snapshot_id
    ]

    children.sort(key=lambda snapshot: (snapshot.version, str(snapshot.snapshot_id)))

    return tuple(children)


def get_snapshot_lineage(
    history: DigitalTwinVersionHistory,
    snapshot_id: UUID,
) -> tuple[DigitalTwinSnapshot, ...]:
    """Return the root-to-target ancestry path, including both endpoints."""

    _validate_history(history)
    _validate_snapshot_id(snapshot_id)

    current = _get_entry(history, snapshot_id)
    lineage = [current.snapshot]

    while current.parent_snapshot_id is not None:
        current = _get_entry(history, current.parent_snapshot_id)
        lineage.append(current.snapshot)

    lineage.reverse()

    return tuple(lineage)


def get_latest_snapshot(
    history: DigitalTwinVersionHistory,
) -> DigitalTwinSnapshot:
    """Return the snapshot with the highest version across the full history."""

    _validate_history(history)

    return max(
        (entry.snapshot for entry in history.entries),
        key=lambda snapshot: (snapshot.version, str(snapshot.snapshot_id)),
    )


def get_latest_snapshot_on_branch(
    history: DigitalTwinVersionHistory,
    snapshot_id: UUID,
) -> DigitalTwinSnapshot:
    """Return the highest-version snapshot in the selected subtree."""

    _validate_history(history)
    _validate_snapshot_id(snapshot_id)

    selected = _get_entry(history, snapshot_id)

    children_by_parent: dict[UUID, list[DigitalTwinSnapshot]] = {}

    for entry in history.entries:
        if entry.parent_snapshot_id is not None:
            children_by_parent.setdefault(entry.parent_snapshot_id, []).append(entry.snapshot)

    latest = selected.snapshot
    pending = [selected.snapshot]

    while pending:
        current = pending.pop()

        if current.version > latest.version:
            latest = current

        pending.extend(children_by_parent.get(current.snapshot_id, ()))

    return latest
