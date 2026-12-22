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


class DigitalTwinMergeProvenance(BaseModel):
    """Immutable audit record describing the sources and result of a branch merge."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    common_ancestor_snapshot_id: UUID
    common_ancestor_version: int = Field(gt=0)
    first_source_snapshot_id: UUID
    first_source_version: int = Field(gt=0)
    second_source_snapshot_id: UUID
    second_source_version: int = Field(gt=0)
    resulting_snapshot_id: UUID
    resulting_version: int = Field(gt=0)
    accepted_second_branch_element_ids: tuple[UUID, ...] = ()

    @model_validator(mode="after")
    def validate_merge_identities(self):
        snapshot_ids = (
            self.common_ancestor_snapshot_id,
            self.first_source_snapshot_id,
            self.second_source_snapshot_id,
            self.resulting_snapshot_id,
        )

        if len(snapshot_ids) != len(set(snapshot_ids)):
            raise ValueError("Merge provenance snapshot identities must be distinct.")

        if self.common_ancestor_version >= self.first_source_version:
            raise ValueError("Common ancestor version must precede the first source.")

        if self.common_ancestor_version >= self.second_source_version:
            raise ValueError("Common ancestor version must precede the second source.")

        if self.resulting_version <= max(
            self.first_source_version,
            self.second_source_version,
        ):
            raise ValueError("Resulting version must exceed both source versions.")

        if len(self.accepted_second_branch_element_ids) != len(
            set(self.accepted_second_branch_element_ids)
        ):
            raise ValueError("Accepted element IDs must be unique.")

        return self


class DigitalTwinRecoveryProvenance(BaseModel):
    """Immutable audit record describing an executed snapshot recovery."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    merge_result_snapshot_id: UUID
    merge_result_version: int = Field(gt=0)
    recovery_target_snapshot_id: UUID
    recovery_target_version: int = Field(gt=0)
    resulting_snapshot_id: UUID
    resulting_version: int = Field(gt=0)
    operation_ids: tuple[UUID, ...] = ()
    affected_element_ids: tuple[UUID, ...] = ()

    @model_validator(mode="after")
    def validate_recovery_identities(self):
        snapshot_ids = (
            self.merge_result_snapshot_id,
            self.recovery_target_snapshot_id,
            self.resulting_snapshot_id,
        )

        if len(snapshot_ids) != len(set(snapshot_ids)):
            raise ValueError("Recovery provenance snapshot identities must be distinct.")

        if self.merge_result_version <= self.recovery_target_version:
            raise ValueError("Merge result version must exceed recovery target version.")

        if self.resulting_version <= self.merge_result_version:
            raise ValueError("Recovery result version must exceed merge result version.")

        if len(self.operation_ids) != len(set(self.operation_ids)):
            raise ValueError("Recovery provenance operation IDs must be unique.")

        if len(self.affected_element_ids) != len(set(self.affected_element_ids)):
            raise ValueError("Recovery provenance affected element IDs must be unique.")

        if len(self.operation_ids) != len(self.affected_element_ids):
            raise ValueError(
                "Recovery provenance must contain one operation ID per affected element."
            )

        return self


class DigitalTwinRecoveryCompensationProvenance(BaseModel):
    """Immutable audit record describing compensation of an executed recovery."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    original_merge_result_snapshot_id: UUID
    original_merge_result_version: int = Field(gt=0)
    recovery_result_snapshot_id: UUID
    recovery_result_version: int = Field(gt=0)
    resulting_snapshot_id: UUID
    resulting_version: int = Field(gt=0)
    operation_ids: tuple[UUID, ...] = ()
    affected_element_ids: tuple[UUID, ...] = ()

    @model_validator(mode="after")
    def validate_compensation_identities(self):
        snapshot_ids = (
            self.original_merge_result_snapshot_id,
            self.recovery_result_snapshot_id,
            self.resulting_snapshot_id,
        )

        if len(snapshot_ids) != len(set(snapshot_ids)):
            raise ValueError("Compensation provenance snapshot identities must be distinct.")

        if self.recovery_result_version <= self.original_merge_result_version:
            raise ValueError("Recovery result version must exceed original merge result version.")

        if self.resulting_version <= self.recovery_result_version:
            raise ValueError("Compensation result version must exceed recovery result version.")

        if len(self.operation_ids) != len(set(self.operation_ids)):
            raise ValueError("Compensation operation IDs must be unique.")

        if len(self.affected_element_ids) != len(set(self.affected_element_ids)):
            raise ValueError("Compensation affected element IDs must be unique.")

        if len(self.operation_ids) != len(self.affected_element_ids):
            raise ValueError("Compensation must record one operation ID per affected element.")

        return self


class DigitalTwinVersionHistory(BaseModel):
    """Immutable, single-root version tree for one building model."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    model_id: UUID
    entries: tuple[DigitalTwinSnapshotHistoryEntry, ...] = Field(
        min_length=1,
        max_length=MAX_VERSION_HISTORY_ENTRIES,
    )
    merge_records: tuple[DigitalTwinMergeProvenance, ...] = ()
    recovery_records: tuple[DigitalTwinRecoveryProvenance, ...] = ()
    compensation_records: tuple[DigitalTwinRecoveryCompensationProvenance, ...] = ()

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

        recorded_results = set()

        for record in self.merge_records:
            if record.resulting_snapshot_id in recorded_results:
                raise ValueError("A resulting snapshot can have only one merge record.")

            recorded_results.add(record.resulting_snapshot_id)

            references = (
                (
                    record.common_ancestor_snapshot_id,
                    record.common_ancestor_version,
                    "common ancestor",
                ),
                (
                    record.first_source_snapshot_id,
                    record.first_source_version,
                    "first source",
                ),
                (
                    record.second_source_snapshot_id,
                    record.second_source_version,
                    "second source",
                ),
                (
                    record.resulting_snapshot_id,
                    record.resulting_version,
                    "result",
                ),
            )

            referenced_entries = {}

            for snapshot_id, expected_version, label in references:
                referenced_entry = entries_by_id.get(snapshot_id)

                if referenced_entry is None:
                    raise ValueError(f"Merge provenance {label} snapshot must exist in history.")

                if referenced_entry.snapshot.version != expected_version:
                    raise ValueError(f"Merge provenance {label} version does not match history.")

                if referenced_entry.snapshot.building_model.model_id != self.model_id:
                    raise ValueError(
                        "Every merge provenance snapshot must belong to the history model."
                    )

                referenced_entries[label] = referenced_entry

            result_entry = referenced_entries["result"]

            if result_entry.parent_snapshot_id != record.first_source_snapshot_id:
                raise ValueError("Merge result must use the first source snapshot as its parent.")

            common_ancestor_id = record.common_ancestor_snapshot_id

            def is_ancestor(ancestor_id, descendant_entry):
                current = descendant_entry

                while current.parent_snapshot_id is not None:
                    if current.parent_snapshot_id == ancestor_id:
                        return True

                    current = entries_by_id[current.parent_snapshot_id]

                return False

            if not is_ancestor(
                common_ancestor_id,
                referenced_entries["first source"],
            ) or not is_ancestor(
                common_ancestor_id,
                referenced_entries["second source"],
            ):
                raise ValueError("Common ancestor must be an ancestor of both source snapshots.")

        recorded_recovery_results = set()

        def is_ancestor(ancestor_id, descendant_entry):
            current = descendant_entry

            while current.parent_snapshot_id is not None:
                if current.parent_snapshot_id == ancestor_id:
                    return True

                current = entries_by_id[current.parent_snapshot_id]

            return False

        for record in self.recovery_records:
            if record.resulting_snapshot_id in recorded_recovery_results:
                raise ValueError("A resulting snapshot can have only one recovery record.")

            if record.resulting_snapshot_id in recorded_results:
                raise ValueError("A snapshot cannot have both merge and recovery result records.")

            recorded_recovery_results.add(record.resulting_snapshot_id)

            references = (
                (
                    record.merge_result_snapshot_id,
                    record.merge_result_version,
                    "merge result",
                ),
                (
                    record.recovery_target_snapshot_id,
                    record.recovery_target_version,
                    "recovery target",
                ),
                (
                    record.resulting_snapshot_id,
                    record.resulting_version,
                    "recovery result",
                ),
            )

            referenced_entries = {}

            for snapshot_id, expected_version, label in references:
                referenced_entry = entries_by_id.get(snapshot_id)

                if referenced_entry is None:
                    raise ValueError(f"Recovery provenance {label} snapshot must exist in history.")

                if referenced_entry.snapshot.version != expected_version:
                    raise ValueError(f"Recovery provenance {label} version does not match history.")

                if referenced_entry.snapshot.building_model.model_id != self.model_id:
                    raise ValueError(
                        "Every recovery provenance snapshot must belong to the history model."
                    )

                referenced_entries[label] = referenced_entry

            result_entry = referenced_entries["recovery result"]

            if result_entry.parent_snapshot_id != record.merge_result_snapshot_id:
                raise ValueError(
                    "Recovery result must use the merge result snapshot as its parent."
                )

            if not is_ancestor(
                record.recovery_target_snapshot_id,
                referenced_entries["merge result"],
            ):
                raise ValueError(
                    "Recovery target must be an ancestor of the merge result snapshot."
                )

            target_elements = {
                element.element_id: element
                for element in referenced_entries[
                    "recovery target"
                ].snapshot.building_model.elements
            }
            result_elements = {
                element.element_id: element
                for element in result_entry.snapshot.building_model.elements
            }

            if result_elements != target_elements:
                raise ValueError(
                    "Recovery result elements must match the recovery target snapshot."
                )

        recorded_compensation_results = set()
        compensated_recovery_results = set()

        for record in self.compensation_records:
            if record.resulting_snapshot_id in recorded_compensation_results:
                raise ValueError("A resulting snapshot can have only one compensation record.")

            if record.resulting_snapshot_id in recorded_results:
                raise ValueError(
                    "A snapshot cannot have both merge and compensation result records."
                )

            if record.resulting_snapshot_id in recorded_recovery_results:
                raise ValueError(
                    "A snapshot cannot have both recovery and compensation result records."
                )

            if record.recovery_result_snapshot_id in compensated_recovery_results:
                raise ValueError("A recovery result can only be compensated once.")

            recorded_compensation_results.add(record.resulting_snapshot_id)
            compensated_recovery_results.add(record.recovery_result_snapshot_id)

            references = (
                (
                    record.original_merge_result_snapshot_id,
                    record.original_merge_result_version,
                    "original merge result",
                ),
                (
                    record.recovery_result_snapshot_id,
                    record.recovery_result_version,
                    "recovery result",
                ),
                (
                    record.resulting_snapshot_id,
                    record.resulting_version,
                    "compensation result",
                ),
            )

            referenced_entries = {}

            for snapshot_id, expected_version, label in references:
                referenced_entry = entries_by_id.get(snapshot_id)

                if referenced_entry is None:
                    raise ValueError(
                        f"Compensation provenance {label} snapshot must exist in history."
                    )

                if referenced_entry.snapshot.version != expected_version:
                    raise ValueError(
                        f"Compensation provenance {label} version does not match history."
                    )

                if referenced_entry.snapshot.building_model.model_id != self.model_id:
                    raise ValueError(
                        "Every compensation provenance snapshot must belong to the history model."
                    )

                referenced_entries[label] = referenced_entry

            original_entry = referenced_entries["original merge result"]
            result_entry = referenced_entries["compensation result"]

            if result_entry.parent_snapshot_id != record.recovery_result_snapshot_id:
                raise ValueError(
                    "Compensation result must use the recovery result snapshot as its parent."
                )

            matching_recovery_records = [
                recovery_record
                for recovery_record in self.recovery_records
                if recovery_record.resulting_snapshot_id == record.recovery_result_snapshot_id
            ]

            if len(matching_recovery_records) != 1:
                raise ValueError(
                    "Compensation must reference exactly one recorded recovery execution."
                )

            recovery_record = matching_recovery_records[0]

            if (
                recovery_record.merge_result_snapshot_id != record.original_merge_result_snapshot_id
                or recovery_record.merge_result_version != record.original_merge_result_version
            ):
                raise ValueError(
                    "Compensation original merge result does not match recovery provenance."
                )

            original_elements = {
                element.element_id: element
                for element in original_entry.snapshot.building_model.elements
            }

            compensation_elements = {
                element.element_id: element
                for element in result_entry.snapshot.building_model.elements
            }

            if compensation_elements != original_elements:
                raise ValueError(
                    "Compensation result elements must match the original merge result snapshot."
                )

        return self


def create_digital_twin_version_history(
    entries: tuple[DigitalTwinSnapshotHistoryEntry, ...],
    merge_records: tuple[DigitalTwinMergeProvenance, ...] = (),
    recovery_records: tuple[DigitalTwinRecoveryProvenance, ...] = (),
    compensation_records: tuple[DigitalTwinRecoveryCompensationProvenance, ...] = (),
) -> DigitalTwinVersionHistory:
    """Create a validated version history without mutating its entries."""

    if not isinstance(entries, (tuple, list)):
        raise TypeError("entries must be a tuple or list of history entries.")

    if not entries:
        raise ValueError("Version history must contain at least one entry.")

    for entry in entries:
        if not isinstance(entry, DigitalTwinSnapshotHistoryEntry):
            raise TypeError("Every entry must be a DigitalTwinSnapshotHistoryEntry instance.")

    if not isinstance(merge_records, (tuple, list)):
        raise TypeError("merge_records must be a tuple or list of provenance records.")

    for record in merge_records:
        if not isinstance(record, DigitalTwinMergeProvenance):
            raise TypeError("Every merge record must be a DigitalTwinMergeProvenance instance.")

    if not isinstance(recovery_records, (tuple, list)):
        raise TypeError("recovery_records must be a tuple or list of provenance records.")

    for record in recovery_records:
        if not isinstance(record, DigitalTwinRecoveryProvenance):
            raise TypeError(
                "Every recovery record must be a DigitalTwinRecoveryProvenance instance."
            )

    if not isinstance(compensation_records, (tuple, list)):
        raise TypeError("compensation_records must be a tuple or list of provenance records.")

    for record in compensation_records:
        if not isinstance(record, DigitalTwinRecoveryCompensationProvenance):
            raise TypeError(
                "Every compensation record must be a "
                "DigitalTwinRecoveryCompensationProvenance instance."
            )

    model_id = entries[0].snapshot.building_model.model_id

    return DigitalTwinVersionHistory(
        model_id=model_id,
        entries=tuple(entries),
        merge_records=tuple(merge_records),
        recovery_records=tuple(recovery_records),
        compensation_records=tuple(compensation_records),
    )
