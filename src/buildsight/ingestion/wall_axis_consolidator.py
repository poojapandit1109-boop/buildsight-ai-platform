"""Consolidate aligned drawing line segments into wall-axis candidates."""

from __future__ import annotations

from math import atan2, degrees, hypot
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from buildsight.ingestion.schemas import DrawingGeometryPrimitive

MAX_WALL_AXIS_GEOMETRIES = 300


class WallAxisConsolidationError(ValueError):
    """Raised when wall-axis consolidation fails."""


class WallAxisConsolidationRequest(BaseModel):
    """Bounded input and tolerances for wall-axis consolidation."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    page_number: int = Field(ge=1, le=20)
    geometries: list[DrawingGeometryPrimitive] = Field(
        min_length=1,
        max_length=MAX_WALL_AXIS_GEOMETRIES,
    )
    minimum_axis_length: float = Field(default=100.0, gt=0, le=1_000_000)
    angle_tolerance_degrees: float = Field(default=5.0, ge=0, le=15)
    collinearity_tolerance: float = Field(default=1.0, ge=0, le=100)
    endpoint_gap_tolerance: float = Field(default=1.0, ge=0, le=100_000)


class WallAxisCandidate(BaseModel):
    """One consolidated geometric axis; not a confirmed building wall."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    orientation: Literal["horizontal", "vertical"]
    x1: float = Field(ge=-1_000_000, le=1_000_000)
    y1: float = Field(ge=-1_000_000, le=1_000_000)
    x2: float = Field(ge=-1_000_000, le=1_000_000)
    y2: float = Field(ge=-1_000_000, le=1_000_000)
    length: float = Field(gt=0, le=2_000_000)
    source_geometry_indices: tuple[int, ...] = Field(
        min_length=1,
        max_length=MAX_WALL_AXIS_GEOMETRIES,
    )


class WallAxisConsolidationResponse(BaseModel):
    """Consolidated wall-axis candidates for one drawing page."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    page_number: int = Field(ge=1, le=20)
    geometry_count: int = Field(ge=1, le=MAX_WALL_AXIS_GEOMETRIES)
    candidate_count: int = Field(ge=0, le=MAX_WALL_AXIS_GEOMETRIES)
    candidates: tuple[WallAxisCandidate, ...] = Field(
        max_length=MAX_WALL_AXIS_GEOMETRIES,
    )


def _canonical_line(
    geometry: DrawingGeometryPrimitive,
) -> tuple[float, float, float, float, float, str]:
    """Return a canonical unit direction, baseline point, angle and orientation."""

    dx = geometry.x2 - geometry.x1
    dy = geometry.y2 - geometry.y1
    length = hypot(dx, dy)

    ux = dx / length
    uy = dy / length

    if abs(ux) >= abs(uy):
        if ux < 0:
            ux, uy = -ux, -uy
        orientation = "horizontal"
    else:
        if uy < 0:
            ux, uy = -ux, -uy
        orientation = "vertical"

    angle = degrees(atan2(uy, ux)) % 180.0

    return ux, uy, geometry.x1, geometry.y1, angle, orientation


def _perpendicular_distance(
    ux: float,
    uy: float,
    origin_x: float,
    origin_y: float,
    x: float,
    y: float,
) -> float:
    """Calculate the distance from a point to an infinite reference line."""

    return abs(ux * (y - origin_y) - uy * (x - origin_x))


def _project(
    ux: float,
    uy: float,
    origin_x: float,
    origin_y: float,
    x: float,
    y: float,
) -> float:
    """Project a point onto a reference line's unit direction."""

    return (x - origin_x) * ux + (y - origin_y) * uy


def _angle_difference(first: float, second: float) -> float:
    difference = abs(first - second)
    return min(difference, 180.0 - difference)


def consolidate_wall_axes(
    request: WallAxisConsolidationRequest,
) -> WallAxisConsolidationResponse:
    """Consolidate compatible line segments without asserting wall semantics."""

    try:
        clusters: list[dict] = []

        for index, geometry in enumerate(request.geometries):
            if geometry.geometry_type != "line":
                continue

            dx = geometry.x2 - geometry.x1
            dy = geometry.y2 - geometry.y1
            segment_length = hypot(dx, dy)

            if segment_length < request.minimum_axis_length:
                continue

            ux, uy, origin_x, origin_y, angle, orientation = _canonical_line(geometry)

            if orientation == "horizontal":
                axis_angle = min(angle, 180.0 - angle)
            else:
                axis_angle = abs(90.0 - angle)

            if axis_angle > request.angle_tolerance_degrees:
                continue

            matching_clusters = []

            for cluster in clusters:
                if cluster["orientation"] != orientation:
                    continue

                if _angle_difference(angle, cluster["angle"]) > request.angle_tolerance_degrees:
                    continue

                distances = (
                    _perpendicular_distance(
                        cluster["ux"],
                        cluster["uy"],
                        cluster["origin_x"],
                        cluster["origin_y"],
                        geometry.x1,
                        geometry.y1,
                    ),
                    _perpendicular_distance(
                        cluster["ux"],
                        cluster["uy"],
                        cluster["origin_x"],
                        cluster["origin_y"],
                        geometry.x2,
                        geometry.y2,
                    ),
                )

                if max(distances) > request.collinearity_tolerance:
                    continue

                projected_start = _project(
                    cluster["ux"],
                    cluster["uy"],
                    cluster["origin_x"],
                    cluster["origin_y"],
                    geometry.x1,
                    geometry.y1,
                )
                projected_end = _project(
                    cluster["ux"],
                    cluster["uy"],
                    cluster["origin_x"],
                    cluster["origin_y"],
                    geometry.x2,
                    geometry.y2,
                )

                candidate_start = min(projected_start, projected_end)
                candidate_end = max(projected_start, projected_end)

                gap = max(
                    0.0,
                    candidate_start - cluster["interval_end"],
                    cluster["interval_start"] - candidate_end,
                )

                if gap <= request.endpoint_gap_tolerance:
                    matching_clusters.append((cluster, candidate_start, candidate_end))

            if not matching_clusters:
                first_projection = _project(ux, uy, origin_x, origin_y, geometry.x1, geometry.y1)
                second_projection = _project(ux, uy, origin_x, origin_y, geometry.x2, geometry.y2)

                clusters.append(
                    {
                        "ux": ux,
                        "uy": uy,
                        "origin_x": origin_x,
                        "origin_y": origin_y,
                        "angle": angle,
                        "orientation": orientation,
                        "interval_start": min(first_projection, second_projection),
                        "interval_end": max(first_projection, second_projection),
                        "indices": [index],
                    }
                )
                continue

            primary, incoming_start, incoming_end = matching_clusters[0]

            primary["interval_start"] = min(primary["interval_start"], incoming_start)
            primary["interval_end"] = max(primary["interval_end"], incoming_end)
            primary["indices"].append(index)

            merged_clusters = [primary]

            for cluster, _, _ in matching_clusters[1:]:
                if (
                    _angle_difference(cluster["angle"], primary["angle"])
                    > request.angle_tolerance_degrees
                ):
                    continue

                cluster_start_x = cluster["origin_x"] + cluster["interval_start"] * cluster["ux"]
                cluster_start_y = cluster["origin_y"] + cluster["interval_start"] * cluster["uy"]
                cluster_end_x = cluster["origin_x"] + cluster["interval_end"] * cluster["ux"]
                cluster_end_y = cluster["origin_y"] + cluster["interval_end"] * cluster["uy"]

                distances = (
                    _perpendicular_distance(
                        primary["ux"],
                        primary["uy"],
                        primary["origin_x"],
                        primary["origin_y"],
                        cluster_start_x,
                        cluster_start_y,
                    ),
                    _perpendicular_distance(
                        primary["ux"],
                        primary["uy"],
                        primary["origin_x"],
                        primary["origin_y"],
                        cluster_end_x,
                        cluster_end_y,
                    ),
                )

                if max(distances) > request.collinearity_tolerance:
                    continue

                projected_start = _project(
                    primary["ux"],
                    primary["uy"],
                    primary["origin_x"],
                    primary["origin_y"],
                    cluster_start_x,
                    cluster_start_y,
                )
                projected_end = _project(
                    primary["ux"],
                    primary["uy"],
                    primary["origin_x"],
                    primary["origin_y"],
                    cluster_end_x,
                    cluster_end_y,
                )

                cluster_start = min(projected_start, projected_end)
                cluster_end = max(projected_start, projected_end)

                gap = max(
                    0.0,
                    cluster_start - primary["interval_end"],
                    primary["interval_start"] - cluster_end,
                )

                if gap > request.endpoint_gap_tolerance:
                    continue

                primary["interval_start"] = min(primary["interval_start"], cluster_start)
                primary["interval_end"] = max(primary["interval_end"], cluster_end)
                primary["indices"].extend(cluster["indices"])
                merged_clusters.append(cluster)

            if len(merged_clusters) > 1:
                clusters = [
                    cluster
                    for cluster in clusters
                    if all(cluster is not merged for merged in merged_clusters[1:])
                ]

        candidates = []

        for cluster in clusters:
            ux = cluster["ux"]
            uy = cluster["uy"]
            origin_x = cluster["origin_x"]
            origin_y = cluster["origin_y"]

            start = cluster["interval_start"]
            end = cluster["interval_end"]

            x1 = origin_x + start * ux
            y1 = origin_y + start * uy
            x2 = origin_x + end * ux
            y2 = origin_y + end * uy

            length = hypot(x2 - x1, y2 - y1)

            if length < request.minimum_axis_length:
                continue

            candidates.append(
                WallAxisCandidate(
                    orientation=cluster["orientation"],
                    x1=x1,
                    y1=y1,
                    x2=x2,
                    y2=y2,
                    length=length,
                    source_geometry_indices=tuple(sorted(set(cluster["indices"]))),
                )
            )

        candidates.sort(
            key=lambda candidate: (
                candidate.orientation,
                candidate.x1,
                candidate.y1,
                candidate.source_geometry_indices,
            )
        )

        return WallAxisConsolidationResponse(
            page_number=request.page_number,
            geometry_count=len(request.geometries),
            candidate_count=len(candidates),
            candidates=tuple(candidates),
        )

    except Exception as exc:
        raise WallAxisConsolidationError(
            "Unable to consolidate drawing wall-axis candidates."
        ) from exc
