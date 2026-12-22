from __future__ import annotations

from enum import StrEnum
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from buildsight.digital_twin.building_spatial_validation import (
    SpatialFindingSeverity,
)
from buildsight.digital_twin.comparison import compare_digital_twin_snapshots
from buildsight.digital_twin.navigation import get_snapshot_lineage
from buildsight.digital_twin.recovery_planning import DigitalTwinRecoveryPlan
from buildsight.digital_twin.version_history import DigitalTwinVersionHistory


class RecoveryReadinessStatus(StrEnum):
    """Overall readiness state for a non-executing recovery assessment."""

    READY = "ready"
    READY_WITH_WARNINGS = "ready_with_warnings"
    BLOCKED = "blocked"


class RecoveryReadinessSeverity(StrEnum):
    """Severity assigned to a recovery readiness finding."""

    ERROR = "error"
    WARNING = "warning"
    INFO = "info"


class RecoveryReadinessFindingCode(StrEnum):
    """Stable machine-readable recovery readiness finding identifiers."""

    MERGE_RESULT_NOT_FOUND = "merge_result_not_found"
    RECOVERY_TARGET_NOT_FOUND = "recovery_target_not_found"
    MERGE_RESULT_VERSION_MISMATCH = "merge_result_version_mismatch"
    RECOVERY_TARGET_VERSION_MISMATCH = "recovery_target_version_mismatch"
    MERGE_PROVENANCE_MISSING = "merge_provenance_missing"
    MERGE_PROVENANCE_AMBIGUOUS = "merge_provenance_ambiguous"
    MERGE_PROVENANCE_MISMATCH = "merge_provenance_mismatch"
    RECOVERY_TARGET_NOT_ANCESTOR = "recovery_target_not_ancestor"
    COMPARISON_MISMATCH = "comparison_mismatch"
    AFFECTED_ELEMENTS_MISMATCH = "affected_elements_mismatch"
    SPATIAL_VALIDATION_ERROR = "spatial_validation_error"
    SPATIAL_VALIDATION_WARNING = "spatial_validation_warning"
    SPATIAL_VALIDATION_INFO = "spatial_validation_info"


class DigitalTwinRecoveryFinding(BaseModel):
    """Immutable, traceable finding from a recovery readiness assessment."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    code: RecoveryReadinessFindingCode
    severity: RecoveryReadinessSeverity
    message: str = Field(min_length=1, max_length=500)
    affected_element_ids: tuple[UUID, ...] = ()

    @model_validator(mode="after")
    def validate_affected_element_ids(self):
        if len(self.affected_element_ids) != len(set(self.affected_element_ids)):
            raise ValueError("Finding affected element IDs must be unique.")

        if self.affected_element_ids != tuple(sorted(self.affected_element_ids, key=str)):
            raise ValueError("Finding affected element IDs must be sorted.")

        return self


class DigitalTwinRecoveryReadinessReport(BaseModel):
    """Immutable assessment of whether a recovery plan is ready for execution."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    merge_result_snapshot_id: UUID
    recovery_target_snapshot_id: UUID
    status: RecoveryReadinessStatus

    checked_snapshot_ids: tuple[UUID, ...]
    affected_element_ids: tuple[UUID, ...]
    findings: tuple[DigitalTwinRecoveryFinding, ...] = ()

    @model_validator(mode="after")
    def validate_report_consistency(self):
        if self.merge_result_snapshot_id == self.recovery_target_snapshot_id:
            raise ValueError("Recovery report snapshot identities must be distinct.")

        if len(self.checked_snapshot_ids) != len(set(self.checked_snapshot_ids)):
            raise ValueError("Checked snapshot IDs must be unique.")

        if self.checked_snapshot_ids != tuple(sorted(self.checked_snapshot_ids, key=str)):
            raise ValueError("Checked snapshot IDs must be sorted.")

        if len(self.affected_element_ids) != len(set(self.affected_element_ids)):
            raise ValueError("Report affected element IDs must be unique.")

        if self.affected_element_ids != tuple(sorted(self.affected_element_ids, key=str)):
            raise ValueError("Report affected element IDs must be sorted.")

        has_errors = any(
            finding.severity == RecoveryReadinessSeverity.ERROR for finding in self.findings
        )
        has_warnings = any(
            finding.severity == RecoveryReadinessSeverity.WARNING for finding in self.findings
        )

        if has_errors and self.status != RecoveryReadinessStatus.BLOCKED:
            raise ValueError("Reports with error findings must be blocked.")

        if (
            not has_errors
            and has_warnings
            and self.status != RecoveryReadinessStatus.READY_WITH_WARNINGS
        ):
            raise ValueError("Reports with warnings must be ready with warnings.")

        if not has_errors and not has_warnings and self.status != RecoveryReadinessStatus.READY:
            raise ValueError("Reports without errors or warnings must be ready.")

        return self


def assess_digital_twin_recovery_readiness(
    history: DigitalTwinVersionHistory,
    plan: DigitalTwinRecoveryPlan,
) -> DigitalTwinRecoveryReadinessReport:
    """Assess a recovery plan without executing recovery or mutating history."""

    if not isinstance(history, DigitalTwinVersionHistory):
        raise TypeError("history must be a DigitalTwinVersionHistory instance.")

    if not isinstance(plan, DigitalTwinRecoveryPlan):
        raise TypeError("plan must be a DigitalTwinRecoveryPlan instance.")

    findings: list[DigitalTwinRecoveryFinding] = []

    entries_by_id = {entry.snapshot.snapshot_id: entry.snapshot for entry in history.entries}

    merge_result = entries_by_id.get(plan.merge_result_snapshot_id)
    recovery_target = entries_by_id.get(plan.recovery_target_snapshot_id)

    checked_ids = tuple(
        sorted(
            (
                snapshot_id
                for snapshot_id in (
                    plan.merge_result_snapshot_id,
                    plan.recovery_target_snapshot_id,
                )
                if snapshot_id in entries_by_id
            ),
            key=str,
        )
    )

    if merge_result is None:
        findings.append(
            DigitalTwinRecoveryFinding(
                code=RecoveryReadinessFindingCode.MERGE_RESULT_NOT_FOUND,
                severity=RecoveryReadinessSeverity.ERROR,
                message="The merge result snapshot is missing from the supplied history.",
            )
        )

    if recovery_target is None:
        findings.append(
            DigitalTwinRecoveryFinding(
                code=RecoveryReadinessFindingCode.RECOVERY_TARGET_NOT_FOUND,
                severity=RecoveryReadinessSeverity.ERROR,
                message="The recovery target snapshot is missing from the supplied history.",
            )
        )

    if merge_result is not None:
        if merge_result.version != plan.merge_result_version:
            findings.append(
                DigitalTwinRecoveryFinding(
                    code=RecoveryReadinessFindingCode.MERGE_RESULT_VERSION_MISMATCH,
                    severity=RecoveryReadinessSeverity.ERROR,
                    message="The merge result version does not match the recovery plan.",
                )
            )

    if recovery_target is not None:
        if recovery_target.version != plan.recovery_target_version:
            findings.append(
                DigitalTwinRecoveryFinding(
                    code=RecoveryReadinessFindingCode.RECOVERY_TARGET_VERSION_MISMATCH,
                    severity=RecoveryReadinessSeverity.ERROR,
                    message="The recovery target version does not match the recovery plan.",
                )
            )

    provenance_records = tuple(
        record
        for record in history.merge_records
        if record.resulting_snapshot_id == plan.merge_result_snapshot_id
    )

    if not provenance_records:
        findings.append(
            DigitalTwinRecoveryFinding(
                code=RecoveryReadinessFindingCode.MERGE_PROVENANCE_MISSING,
                severity=RecoveryReadinessSeverity.ERROR,
                message="The merge result has no provenance record in the supplied history.",
            )
        )
    elif len(provenance_records) != 1:
        findings.append(
            DigitalTwinRecoveryFinding(
                code=RecoveryReadinessFindingCode.MERGE_PROVENANCE_AMBIGUOUS,
                severity=RecoveryReadinessSeverity.ERROR,
                message="The merge result has multiple provenance records.",
            )
        )
    elif provenance_records[0] != plan.merge_provenance:
        findings.append(
            DigitalTwinRecoveryFinding(
                code=RecoveryReadinessFindingCode.MERGE_PROVENANCE_MISMATCH,
                severity=RecoveryReadinessSeverity.ERROR,
                message="The plan provenance does not match the supplied history.",
            )
        )

    if merge_result is not None and recovery_target is not None:
        lineage = get_snapshot_lineage(
            history,
            plan.merge_result_snapshot_id,
        )
        ancestor_ids = {snapshot.snapshot_id for snapshot in lineage[:-1]}

        if plan.recovery_target_snapshot_id not in ancestor_ids:
            findings.append(
                DigitalTwinRecoveryFinding(
                    code=RecoveryReadinessFindingCode.RECOVERY_TARGET_NOT_ANCESTOR,
                    severity=RecoveryReadinessSeverity.ERROR,
                    message="The recovery target is not an ancestor of the merge result.",
                )
            )

        actual_comparison = compare_digital_twin_snapshots(
            recovery_target,
            merge_result,
        )

        if actual_comparison != plan.comparison:
            findings.append(
                DigitalTwinRecoveryFinding(
                    code=RecoveryReadinessFindingCode.COMPARISON_MISMATCH,
                    severity=RecoveryReadinessSeverity.ERROR,
                    message="The plan comparison does not match the current snapshots.",
                )
            )

        actual_affected_ids = tuple(
            sorted(
                (
                    change.element_id
                    for group in (
                        actual_comparison.added_elements,
                        actual_comparison.removed_elements,
                        actual_comparison.modified_elements,
                    )
                    for change in group
                ),
                key=str,
            )
        )

        if plan.affected_element_ids != actual_affected_ids:
            findings.append(
                DigitalTwinRecoveryFinding(
                    code=RecoveryReadinessFindingCode.AFFECTED_ELEMENTS_MISMATCH,
                    severity=RecoveryReadinessSeverity.ERROR,
                    message="The plan affected element IDs do not match the current snapshots.",
                    affected_element_ids=actual_affected_ids,
                )
            )

        valid_element_ids = {
            element.element_id
            for snapshot in (recovery_target, merge_result)
            for element in snapshot.building_model.elements
        }

        invalid_affected_ids = tuple(
            sorted(
                set(plan.affected_element_ids) - valid_element_ids,
                key=str,
            )
        )

        if invalid_affected_ids:
            findings.append(
                DigitalTwinRecoveryFinding(
                    code=RecoveryReadinessFindingCode.AFFECTED_ELEMENTS_MISMATCH,
                    severity=RecoveryReadinessSeverity.ERROR,
                    message="Some affected element IDs do not exist in either checked snapshot.",
                    affected_element_ids=invalid_affected_ids,
                )
            )

    for snapshot in (recovery_target,):
        if snapshot is None:
            continue

        for spatial_finding in snapshot.spatial_validation_report.findings:
            if spatial_finding.severity == SpatialFindingSeverity.ERROR:
                severity = RecoveryReadinessSeverity.ERROR
                code = RecoveryReadinessFindingCode.SPATIAL_VALIDATION_ERROR
            elif spatial_finding.severity == SpatialFindingSeverity.WARNING:
                severity = RecoveryReadinessSeverity.WARNING
                code = RecoveryReadinessFindingCode.SPATIAL_VALIDATION_WARNING
            else:
                severity = RecoveryReadinessSeverity.INFO
                code = RecoveryReadinessFindingCode.SPATIAL_VALIDATION_INFO

            findings.append(
                DigitalTwinRecoveryFinding(
                    code=code,
                    severity=severity,
                    message=(f"Snapshot {snapshot.snapshot_id}: {spatial_finding.message}"),
                    affected_element_ids=tuple(sorted(spatial_finding.element_ids, key=str)),
                )
            )

    has_errors = any(finding.severity == RecoveryReadinessSeverity.ERROR for finding in findings)
    has_warnings = any(
        finding.severity == RecoveryReadinessSeverity.WARNING for finding in findings
    )

    if has_errors:
        status = RecoveryReadinessStatus.BLOCKED
    elif has_warnings:
        status = RecoveryReadinessStatus.READY_WITH_WARNINGS
    else:
        status = RecoveryReadinessStatus.READY

    findings.sort(
        key=lambda finding: (
            finding.code.value,
            finding.severity.value,
            finding.message,
            tuple(str(item) for item in finding.affected_element_ids),
        )
    )

    return DigitalTwinRecoveryReadinessReport(
        merge_result_snapshot_id=plan.merge_result_snapshot_id,
        recovery_target_snapshot_id=plan.recovery_target_snapshot_id,
        status=status,
        checked_snapshot_ids=checked_ids,
        affected_element_ids=plan.affected_element_ids,
        findings=tuple(findings),
    )
