from __future__ import annotations

import math
from collections import defaultdict
from enum import StrEnum
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

from buildsight.estimation.quantity_takeoff import (
    MAX_QUANTITY_VALUE,
    QuantityTakeoffReport,
)
from buildsight.geometry.construction_elements import ConstructionElementType
from buildsight.geometry.model_3d import Geometry3DUnit

MAX_MATERIAL_RULES = 1000
MAX_MATERIAL_NAME_LENGTH = 120
MAX_MATERIAL_UNIT_LENGTH = 24


def _is_finite_number(value: object) -> bool:
    """Return whether a value is a finite numeric scalar."""

    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False

    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def _validate_non_negative_quantity(value: object, label: str) -> float:
    """Validate and normalize a calculated non-negative quantity."""

    if not _is_finite_number(value):
        raise ValueError(f"{label} must be a finite number.")

    result = float(value)

    if result < 0 or result > MAX_QUANTITY_VALUE:
        raise ValueError(f"{label} is outside the supported range.")

    return result


def _validate_positive_quantity(value: object, label: str) -> float:
    """Validate and normalize a positive quantity."""

    result = _validate_non_negative_quantity(value, label)

    if result <= 0:
        raise ValueError(f"{label} must be positive.")

    return result


class MaterialQuantityBasis(StrEnum):
    """Geometric basis used by a material consumption rule."""

    AREA = "area"
    VOLUME = "volume"


class MaterialQuantityRule(BaseModel):
    """Explicit material consumption specification for selected elements.

    consumption_rate is expressed per one unit of basis_unit.
    For example, 2.5 kg per m² is represented by a rate of 2.5,
    material_unit="kg", basis=AREA, and basis_unit="m²".

    application_factor must be supplied explicitly. It can represent
    a documented number of coats, layers, or another approved multiplier.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    material_name: str = Field(
        min_length=1,
        max_length=MAX_MATERIAL_NAME_LENGTH,
    )
    target_element_ids: tuple[UUID, ...] = Field(min_length=1, max_length=1000)
    basis: MaterialQuantityBasis
    consumption_rate: float = Field(gt=0, allow_inf_nan=False)
    material_unit: str = Field(
        min_length=1,
        max_length=MAX_MATERIAL_UNIT_LENGTH,
    )
    basis_unit: str = Field(min_length=1, max_length=16)
    application_factor: float = Field(gt=0, allow_inf_nan=False)

    @field_validator("material_name", "material_unit", "basis_unit")
    @classmethod
    def normalize_text(cls, value: str) -> str:
        normalized = value.strip()

        if not normalized:
            raise ValueError("Text values must not be blank.")

        return normalized

    @field_validator("consumption_rate", "application_factor", mode="before")
    @classmethod
    def validate_numeric_values(cls, value):
        return _validate_positive_quantity(value, "Material rule value")

    @field_validator("target_element_ids")
    @classmethod
    def require_unique_target_ids(cls, value):
        if len(value) != len(set(value)):
            raise ValueError("Material rule target element IDs must be unique.")

        return value


class ElementMaterialQuantity(BaseModel):
    """Calculated material quantity for one element and one rule."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    element_id: UUID
    element_name: str = Field(min_length=1, max_length=120)
    element_type: ConstructionElementType
    material_name: str = Field(min_length=1, max_length=MAX_MATERIAL_NAME_LENGTH)
    basis: MaterialQuantityBasis
    geometric_quantity: float = Field(ge=0, allow_inf_nan=False)
    basis_unit: str = Field(min_length=1, max_length=16)
    consumption_rate: float = Field(gt=0, allow_inf_nan=False)
    material_unit: str = Field(min_length=1, max_length=MAX_MATERIAL_UNIT_LENGTH)
    application_factor: float = Field(gt=0, allow_inf_nan=False)
    material_quantity: float = Field(ge=0, allow_inf_nan=False)

    @field_validator(
        "geometric_quantity",
        "material_quantity",
        mode="before",
    )
    @classmethod
    def validate_non_negative_quantities(cls, value):
        if value is None:
            return value

        return _validate_non_negative_quantity(value, "Element material quantity")

    @field_validator("consumption_rate", "application_factor", mode="before")
    @classmethod
    def validate_positive_rule_values(cls, value):
        return _validate_positive_quantity(value, "Element material rule value")

    @model_validator(mode="after")
    def validate_calculated_quantity(self):
        expected = self.geometric_quantity * self.consumption_rate * self.application_factor

        if not math.isfinite(expected) or expected > MAX_QUANTITY_VALUE:
            raise ValueError("Calculated material quantity exceeds supported limits.")

        if not math.isclose(
            self.material_quantity,
            expected,
            rel_tol=1e-12,
            abs_tol=1e-12,
        ):
            raise ValueError("Material quantity does not match its rule inputs.")

        return self


class MaterialQuantityAggregate(BaseModel):
    """Material quantity totals grouped by material and output unit."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    material_name: str = Field(min_length=1, max_length=MAX_MATERIAL_NAME_LENGTH)
    material_unit: str = Field(min_length=1, max_length=MAX_MATERIAL_UNIT_LENGTH)
    element_count: int = Field(ge=1)
    total_quantity: float = Field(ge=0, allow_inf_nan=False)

    @field_validator("total_quantity", mode="before")
    @classmethod
    def validate_total(cls, value):
        return _validate_non_negative_quantity(value, "Aggregate material quantity")


class MaterialQuantityReport(BaseModel):
    """Immutable material quantity report derived from a geometric takeoff."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    model_id: UUID
    building_name: str = Field(min_length=1, max_length=120)
    unit: Geometry3DUnit
    element_quantities: tuple[ElementMaterialQuantity, ...]
    aggregates: tuple[MaterialQuantityAggregate, ...]
    rule_count: int = Field(ge=1)
    calculation_count: int = Field(ge=1)

    @model_validator(mode="after")
    def validate_report_reconciliation(self):
        if self.calculation_count != len(self.element_quantities):
            raise ValueError("Report calculation_count must match element quantities.")

        expected_groups: dict[tuple[str, str], list[ElementMaterialQuantity]] = defaultdict(list)

        for item in self.element_quantities:
            expected_groups[(item.material_name, item.material_unit)].append(item)

        actual_groups = {}

        for aggregate in self.aggregates:
            key = (aggregate.material_name, aggregate.material_unit)

            if key in actual_groups:
                raise ValueError("Material aggregates must have unique material/unit groups.")

            actual_groups[key] = aggregate

        if set(actual_groups) != set(expected_groups):
            raise ValueError("Material aggregates must match calculated material groups.")

        for key, items in expected_groups.items():
            aggregate = actual_groups[key]
            expected_total = math.fsum(item.material_quantity for item in items)

            distinct_element_count = len({item.element_id for item in items})

            if aggregate.element_count != distinct_element_count:
                raise ValueError("Material aggregate element_count must match distinct elements.")

            if not math.isclose(
                aggregate.total_quantity,
                expected_total,
                rel_tol=1e-12,
                abs_tol=1e-12,
            ):
                raise ValueError("Material aggregate total does not match its elements.")

        return self


def _expected_basis_unit(
    unit: Geometry3DUnit,
    basis: MaterialQuantityBasis,
) -> str:
    """Return the exact geometric unit required by a report and basis."""

    if unit == Geometry3DUnit.MILLIMETRES:
        return "mm²" if basis == MaterialQuantityBasis.AREA else "mm³"

    if unit == Geometry3DUnit.METRES:
        return "m²" if basis == MaterialQuantityBasis.AREA else "m³"

    raise ValueError("Unsupported geometric report unit.")


def _build_aggregates(
    quantities: tuple[ElementMaterialQuantity, ...],
) -> tuple[MaterialQuantityAggregate, ...]:
    grouped: dict[tuple[str, str], list[ElementMaterialQuantity]] = {}

    for item in quantities:
        key = (item.material_name, item.material_unit)
        grouped.setdefault(key, []).append(item)

    aggregates = []

    for (material_name, material_unit), items in grouped.items():
        total = math.fsum(item.material_quantity for item in items)

        aggregates.append(
            MaterialQuantityAggregate(
                material_name=material_name,
                material_unit=material_unit,
                element_count=len({item.element_id for item in items}),
                total_quantity=_validate_non_negative_quantity(
                    total,
                    "Aggregate material quantity",
                ),
            )
        )

    return tuple(aggregates)


def calculate_material_quantities(
    report: QuantityTakeoffReport,
    rules: tuple[MaterialQuantityRule, ...],
) -> MaterialQuantityReport:
    """Calculate material quantities from explicit rules and geometric data.

    Rules target exact element IDs. A rule's basis unit must exactly match
    the corresponding geometric quantity unit in the source report.

    Volume-based rules reject any targeted element whose volume is
    unavailable. No missing geometry, material specification, density,
    thickness, waste, cost, or procurement quantity is inferred.

    The source report and its elements are never modified.
    """

    if not isinstance(report, QuantityTakeoffReport):
        raise TypeError("report must be a QuantityTakeoffReport instance.")

    if not isinstance(rules, tuple):
        raise TypeError("rules must be a tuple of MaterialQuantityRule instances.")

    if not rules:
        raise ValueError("At least one material quantity rule is required.")

    if len(rules) > MAX_MATERIAL_RULES:
        raise ValueError("Too many material quantity rules.")

    if any(not isinstance(rule, MaterialQuantityRule) for rule in rules):
        raise TypeError("Every rule must be a MaterialQuantityRule instance.")

    elements_by_id = {item.element_id: item for item in report.element_quantities}

    calculated = []

    for rule in rules:
        expected_unit = _expected_basis_unit(report.unit, rule.basis)

        if rule.basis_unit != expected_unit:
            raise ValueError(
                f"Rule basis unit {rule.basis_unit!r} does not match "
                f"the report unit {expected_unit!r}."
            )

        for element_id in rule.target_element_ids:
            element = elements_by_id.get(element_id)

            if element is None:
                raise ValueError(f"Rule target element {element_id} is not in the report.")

            if rule.basis == MaterialQuantityBasis.AREA:
                geometric_quantity = element.surface_area
            else:
                if element.volume is None:
                    raise ValueError(
                        f"Volume is unavailable for target element "
                        f"{element.element_name!r}; status is "
                        f"{element.volume_status.value!r}."
                    )

                geometric_quantity = element.volume

            result = geometric_quantity * rule.consumption_rate * rule.application_factor

            calculated.append(
                ElementMaterialQuantity(
                    element_id=element.element_id,
                    element_name=element.element_name,
                    element_type=element.element_type,
                    material_name=rule.material_name,
                    basis=rule.basis,
                    geometric_quantity=geometric_quantity,
                    basis_unit=rule.basis_unit,
                    consumption_rate=rule.consumption_rate,
                    material_unit=rule.material_unit,
                    application_factor=rule.application_factor,
                    material_quantity=_validate_non_negative_quantity(
                        result,
                        "Calculated material quantity",
                    ),
                )
            )

    quantities = tuple(calculated)
    aggregates = _build_aggregates(quantities)

    return MaterialQuantityReport(
        model_id=report.model_id,
        building_name=report.building_name,
        unit=report.unit,
        element_quantities=quantities,
        aggregates=aggregates,
        rule_count=len(rules),
        calculation_count=len(quantities),
    )
