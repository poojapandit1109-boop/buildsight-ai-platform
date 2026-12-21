from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from buildsight.digital_twin.snapshot import DigitalTwinSnapshot

MAX_VERSION_HISTORY_ENTRIES = 10_000


class DigitalTwinSnapshotHistoryEntry(BaseModel):
    """One immutable snapshot and its optional parent in a version lineage."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    snapshot: DigitalTwinSnapshot
    parent_snapshot_id: UUID | None = None

    @model_validator(mode="after")
    def validate_parent_identity(self):
        if self.parent_snapshot_id == self.snapshot.snapshot_id:
            raise ValueError("A snapshot cannot be its own parent.")
        return self


class DigitalTwinVersionHistory(BaseModel):
    """Immutable, single-root version tree for one building model."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    model_id: UUID
    entries: tuple[DigitalTwinSnapshotHistoryEntry, ...] = Field(
        min_length=1,
        max_length=MAX_VERSION_HISTORY_ENTRIES,
    )

    @model_validator(mode="after")
    def validate_history_lineage(self):
        snapshot_ids = [entry.snapshot.snapshot_id for entry in self.entries]
        versions = [entry.snapshot.version for entry in self.entries]

        if len(snapshot_ids) != len(set(snapshot_ids)):
            raise ValueError("Snapshot IDs must be unique within version history.")

        if len(versions) != len(set(versions)):
            raise ValueError("Snapshot versions must be unique within version history.")

        for entry in self.entries:
            if entry.snapshot.building_model.model_id != self.model_id:
                raise ValueError("Every snapshot must belong to the history model_id.")

        entries_by_id = {entry.snapshot.snapshot_id: entry for entry in self.entries}

        roots = [entry for entry in self.entries if entry.parent_snapshot_id is None]

        if len(roots) != 1:
            raise ValueError("Version history must contain exactly one root snapshot.")

        for entry in self.entries:
            parent_id = entry.parent_snapshot_id

            if parent_id is None:
                continue

            parent = entries_by_id.get(parent_id)

            if parent is None:
                raise ValueError("Every parent snapshot must exist in the version history.")

            if parent.snapshot.version >= entry.snapshot.version:
                raise ValueError("Parent snapshot versions must precede child versions.")

        return self


def create_digital_twin_version_history(
    entries: tuple[DigitalTwinSnapshotHistoryEntry, ...],
) -> DigitalTwinVersionHistory:
    """Create a validated version history without mutating its entries."""

    if not isinstance(entries, (tuple, list)):
        raise TypeError("entries must be a tuple or list of history entries.")

    if not entries:
        raise ValueError("Version history must contain at least one entry.")

    for entry in entries:
        if not isinstance(entry, DigitalTwinSnapshotHistoryEntry):
            raise TypeError("Every entry must be a DigitalTwinSnapshotHistoryEntry instance.")

    model_id = entries[0].snapshot.building_model.model_id

    return DigitalTwinVersionHistory(
        model_id=model_id,
        entries=tuple(entries),
    )
