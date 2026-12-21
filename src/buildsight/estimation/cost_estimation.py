from __future__ import annotations

import math
from collections import defaultdict
from enum import StrEnum
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from buildsight.estimation.material_quantities import MaterialQuantityReport
from buildsight.estimation.quantity_takeoff import (
    MAX_QUANTITY_VALUE,
    QuantityTakeoffReport,
)

MAX_COST_RULES = 1000
MAX_COST_LINE_ITEMS = 100_000
MAX_RESOURCE_NAME_LENGTH = 120
MAX_COST_UNIT_LENGTH = 24


def _is_finite_number(value: object) -> bool:
    """Return whether a value is a finite numeric scalar."""

    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False

    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def _validate_non_negative(value: object, label: str) -> float:
    """Validate and normalize a bounded non-negative numeric value."""

    if not _is_finite_number(value):
        raise ValueError(f"{label} must be a finite number.")

    result = float(value)

    if result < 0 or result > MAX_QUANTITY_VALUE:
        raise ValueError(f"{label} is outside the supported range.")

    return result


def _validate_positive(value: object, label: str) -> float:
    """Validate and normalize a bounded positive numeric value."""

    result = _validate_non_negative(value, label)

    if result <= 0:
        raise ValueError(f"{label} must be positive.")

    return result


def _normalize_text(value: str, label: str) -> str:
    """Strip text and reject blank values."""

    normalized = value.strip()

    if not normalized:
        raise ValueError(f"{label} must not be blank.")

    return normalized


class CostCategory(StrEnum):
    """Construction cost classification."""

    MATERIAL = "material"
    LABOUR = "labour"
    EQUIPMENT = "equipment"


class MaterialCostRule(BaseModel):
    """Explicit unit price for one material and its exact quantity unit."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    material_name: str = Field(min_length=1, max_length=120)
    material_unit: str = Field(min_length=1, max_length=MAX_COST_UNIT_LENGTH)
    unit_price: float = Field(ge=0, allow_inf_nan=False)
    currency: str = Field(pattern=r"^[A-Z]{3}$")

    @field_validator("material_name", "material_unit")
    @classmethod
    def normalize_text_fields(cls, value: str) -> str:
        return _normalize_text(value, "Material pricing text")

    @field_validator("unit_price", mode="before")
    @classmethod
    def validate_price(cls, value: object) -> float:
        return _validate_non_negative(value, "Material unit price")


class ResourceCostRule(BaseModel):
    """Explicit labour or equipment usage and unit price for selected elements.

    quantity_per_element is supplied by the estimator. It is not inferred
    from geometry, productivity assumptions, or market data.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    category: CostCategory
    resource_name: str = Field(min_length=1, max_length=MAX_RESOURCE_NAME_LENGTH)
    target_element_ids: tuple[UUID, ...] = Field(min_length=1, max_length=1000)
    quantity_per_element: float = Field(gt=0, allow_inf_nan=False)
    quantity_unit: str = Field(min_length=1, max_length=MAX_COST_UNIT_LENGTH)
    unit_price: float = Field(ge=0, allow_inf_nan=False)
    currency: str = Field(pattern=r"^[A-Z]{3}$")

    @field_validator("category", mode="before")
    @classmethod
    def reject_material_resource_category(cls, value: object) -> object:
        if value == CostCategory.MATERIAL or value == CostCategory.MATERIAL.value:
            raise ValueError("Resource cost rules must be labour or equipment.")
        return value

    @field_validator("resource_name", "quantity_unit")
    @classmethod
    def normalize_text_fields(cls, value: str) -> str:
        return _normalize_text(value, "Resource pricing text")

    @field_validator("target_element_ids")
    @classmethod
    def require_unique_target_ids(cls, value: tuple[UUID, ...]) -> tuple[UUID, ...]:
        if len(value) != len(set(value)):
            raise ValueError("Resource target element IDs must be unique.")
        return value

    @field_validator("quantity_per_element", mode="before")
    @classmethod
    def validate_resource_quantity(cls, value: object) -> float:
        return _validate_positive(value, "Resource quantity")

    @field_validator("unit_price", mode="before")
    @classmethod
    def validate_resource_price(cls, value: object) -> float:
        return _validate_non_negative(value, "Resource unit price")


class CostLineItem(BaseModel):
    """One priced material aggregate or one element resource allocation."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    category: CostCategory
    item_name: str = Field(min_length=1, max_length=MAX_RESOURCE_NAME_LENGTH)
    element_id: UUID | None = None
    element_count: int = Field(ge=1)
    quantity: float = Field(ge=0, allow_inf_nan=False)
    quantity_unit: str = Field(min_length=1, max_length=MAX_COST_UNIT_LENGTH)
    unit_price: float = Field(ge=0, allow_inf_nan=False)
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    total_cost: float = Field(ge=0, allow_inf_nan=False)

    @field_validator("item_name", "quantity_unit")
    @classmethod
    def normalize_text_fields(cls, value: str) -> str:
        return _normalize_text(value, "Cost line item text")

    @field_validator("quantity", "unit_price", "total_cost", mode="before")
    @classmethod
    def validate_amounts(cls, value: object) -> float:
        return _validate_non_negative(value, "Cost line item amount")

    @model_validator(mode="after")
    def validate_line_total(self) -> CostLineItem:
        expected = self.quantity * self.unit_price

        if not math.isfinite(expected) or expected > MAX_QUANTITY_VALUE:
            raise ValueError("Cost line total exceeds supported limits.")

        if not math.isclose(
            self.total_cost,
            expected,
            rel_tol=1e-12,
            abs_tol=1e-12,
        ):
            raise ValueError("Cost line total does not match quantity and unit price.")

        if self.category == CostCategory.MATERIAL and self.element_id is not None:
            raise ValueError("Material aggregate lines must not have an element ID.")

        if self.category != CostCategory.MATERIAL and self.element_id is None:
            raise ValueError("Labour and equipment lines require an element ID.")

        return self


class CostAggregate(BaseModel):
    """Category total grouped by currency."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    category: CostCategory
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    line_item_count: int = Field(ge=1)
    total_cost: float = Field(ge=0, allow_inf_nan=False)

    @field_validator("total_cost", mode="before")
    @classmethod
    def validate_total(cls, value: object) -> float:
        return _validate_non_negative(value, "Cost aggregate total")


class CostEstimateReport(BaseModel):
    """Immutable construction cost report with currency-safe aggregates."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    model_id: UUID
    building_name: str = Field(min_length=1, max_length=120)
    line_items: tuple[CostLineItem, ...] = Field(min_length=1, max_length=MAX_COST_LINE_ITEMS)
    aggregates: tuple[CostAggregate, ...] = Field(min_length=1)
    material_rule_count: int = Field(ge=1, le=MAX_COST_RULES)
    resource_rule_count: int = Field(ge=0, le=MAX_COST_RULES)

    @model_validator(mode="after")
    def validate_report_reconciliation(self) -> CostEstimateReport:
        expected_groups: dict[tuple[CostCategory, str], list[CostLineItem]] = defaultdict(list)

        for item in self.line_items:
            expected_groups[(item.category, item.currency)].append(item)

        actual_groups: dict[tuple[CostCategory, str], CostAggregate] = {}

        for aggregate in self.aggregates:
            key = (aggregate.category, aggregate.currency)

            if key in actual_groups:
                raise ValueError("Cost aggregates must have unique category/currency groups.")

            actual_groups[key] = aggregate

        if set(actual_groups) != set(expected_groups):
            raise ValueError("Cost aggregates must match the line item groups.")

        for key, items in expected_groups.items():
            aggregate = actual_groups[key]
            expected_total = math.fsum(item.total_cost for item in items)

            if aggregate.line_item_count != len(items):
                raise ValueError("Cost aggregate line item count does not reconcile.")

            if not math.isfinite(expected_total) or expected_total > MAX_QUANTITY_VALUE:
                raise ValueError("Cost aggregate total exceeds supported limits.")

            if not math.isclose(
                aggregate.total_cost,
                expected_total,
                rel_tol=1e-12,
                abs_tol=1e-12,
            ):
                raise ValueError("Cost aggregate total does not reconcile.")

        return self


def _build_cost_aggregates(
    line_items: tuple[CostLineItem, ...],
) -> tuple[CostAggregate, ...]:
    """Build category and currency-specific totals."""

    grouped: dict[tuple[CostCategory, str], list[CostLineItem]] = defaultdict(list)

    for item in line_items:
        grouped[(item.category, item.currency)].append(item)

    aggregates = []

    for (category, currency), items in grouped.items():
        total = math.fsum(item.total_cost for item in items)

        aggregates.append(
            CostAggregate(
                category=category,
                currency=currency,
                line_item_count=len(items),
                total_cost=_validate_non_negative(total, "Cost aggregate total"),
            )
        )

    return tuple(aggregates)


def calculate_cost_estimate(
    material_report: MaterialQuantityReport,
    material_rules: tuple[MaterialCostRule, ...],
    resource_rules: tuple[ResourceCostRule, ...] = (),
    quantity_report: QuantityTakeoffReport | None = None,
) -> CostEstimateReport:
    """Price material quantities and explicitly supplied labour/equipment usage.

    Every material aggregate must have exactly one matching price rule,
    matched by exact material name and material unit. Unused or duplicate
    material pricing rules are rejected.

    Resource rules target exact element IDs and provide an explicit quantity
    per element. Resource quantities are not inferred.

    All totals are grouped by category and currency. Different currencies
    are never combined into a single grand total.
    """

    if not isinstance(material_report, MaterialQuantityReport):
        raise TypeError("material_report must be a MaterialQuantityReport instance.")

    if not isinstance(material_rules, tuple):
        raise TypeError("material_rules must be a tuple.")

    if not isinstance(resource_rules, tuple):
        raise TypeError("resource_rules must be a tuple.")

    if any(not isinstance(rule, ResourceCostRule) for rule in resource_rules):
        raise TypeError("Every resource rule must be a ResourceCostRule.")

    if quantity_report is not None and not isinstance(quantity_report, QuantityTakeoffReport):
        raise TypeError("quantity_report must be a QuantityTakeoffReport instance.")

    if resource_rules and quantity_report is None:
        raise ValueError("quantity_report is required when labour or equipment rules are supplied.")

    if quantity_report is not None and (
        quantity_report.model_id != material_report.model_id
        or quantity_report.building_name != material_report.building_name
    ):
        raise ValueError("Quantity and material reports must refer to the same building model.")

    if len(material_rules) > MAX_COST_RULES or len(resource_rules) > MAX_COST_RULES:
        raise ValueError("Too many cost estimation rules.")

    if any(not isinstance(rule, MaterialCostRule) for rule in material_rules):
        raise TypeError("Every material pricing rule must be a MaterialCostRule.")

    material_rule_map: dict[tuple[str, str], MaterialCostRule] = {}

    for rule in material_rules:
        key = (rule.material_name, rule.material_unit)

        if key in material_rule_map:
            raise ValueError("Duplicate material pricing rule.")

        material_rule_map[key] = rule

    expected_material_keys = {
        (item.material_name, item.material_unit) for item in material_report.aggregates
    }

    if set(material_rule_map) != expected_material_keys:
        missing = expected_material_keys - set(material_rule_map)
        unused = set(material_rule_map) - expected_material_keys

        details = []

        if missing:
            details.append(f"missing prices for {sorted(missing)!r}")

        if unused:
            details.append(f"unused pricing rules {sorted(unused)!r}")

        raise ValueError(
            "Material pricing rules do not match the material report: " + "; ".join(details)
        )

    element_ids = (
        {item.element_id for item in quantity_report.element_quantities}
        if quantity_report is not None
        else set()
    )

    line_items: list[CostLineItem] = []

    for aggregate in material_report.aggregates:
        rule = material_rule_map[(aggregate.material_name, aggregate.material_unit)]
        total = aggregate.total_quantity * rule.unit_price

        line_items.append(
            CostLineItem(
                category=CostCategory.MATERIAL,
                item_name=aggregate.material_name,
                element_id=None,
                element_count=aggregate.element_count,
                quantity=aggregate.total_quantity,
                quantity_unit=aggregate.material_unit,
                unit_price=rule.unit_price,
                currency=rule.currency,
                total_cost=_validate_non_negative(total, "Material total cost"),
            )
        )

    for rule in resource_rules:
        for element_id in rule.target_element_ids:
            if element_id not in element_ids:
                raise ValueError(
                    f"Resource target element {element_id} is not in the material report."
                )

            total = rule.quantity_per_element * rule.unit_price

            line_items.append(
                CostLineItem(
                    category=rule.category,
                    item_name=rule.resource_name,
                    element_id=element_id,
                    element_count=1,
                    quantity=rule.quantity_per_element,
                    quantity_unit=rule.quantity_unit,
                    unit_price=rule.unit_price,
                    currency=rule.currency,
                    total_cost=_validate_non_negative(total, "Resource total cost"),
                )
            )

            if len(line_items) > MAX_COST_LINE_ITEMS:
                raise ValueError("Cost estimate exceeds the maximum line item count.")

    if len(line_items) > MAX_COST_LINE_ITEMS:
        raise ValueError("Cost estimate exceeds the maximum line item count.")

    items = tuple(line_items)
    aggregates = _build_cost_aggregates(items)

    return CostEstimateReport(
        model_id=material_report.model_id,
        building_name=material_report.building_name,
        line_items=items,
        aggregates=aggregates,
        material_rule_count=len(material_rules),
        resource_rule_count=len(resource_rules),
    )
