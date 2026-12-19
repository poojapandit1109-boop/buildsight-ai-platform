from math import atan2, degrees, hypot

from buildsight.ingestion.schemas import (
    DrawingGeometryPrimitive,
    DrawingSpatialRelationship,
    DrawingSpatialRelationshipRequest,
    DrawingSpatialRelationshipResponse,
)

MAX_RETURNED_RELATIONSHIPS = 20_000
GEOMETRY_EPSILON = 1e-9


class DrawingSpatialRelationshipError(Exception):
    """Raised when spatial relationship detection fails."""


def _cross(
    ax: float,
    ay: float,
    bx: float,
    by: float,
) -> float:
    return ax * by - ay * bx


def _orientation(
    a: tuple[float, float],
    b: tuple[float, float],
    c: tuple[float, float],
) -> float:
    return _cross(
        b[0] - a[0],
        b[1] - a[1],
        c[0] - a[0],
        c[1] - a[1],
    )


def _point_on_segment(
    point: tuple[float, float],
    start: tuple[float, float],
    end: tuple[float, float],
) -> bool:
    segment_length = hypot(
        end[0] - start[0],
        end[1] - start[1],
    )

    orientation_tolerance = GEOMETRY_EPSILON * segment_length

    if abs(_orientation(start, end, point)) > orientation_tolerance:
        return False

    return (
        min(start[0], end[0]) - GEOMETRY_EPSILON
        <= point[0]
        <= max(start[0], end[0]) + GEOMETRY_EPSILON
        and min(start[1], end[1]) - GEOMETRY_EPSILON
        <= point[1]
        <= max(start[1], end[1]) + GEOMETRY_EPSILON
    )


def _segments_intersect(
    a: tuple[float, float],
    b: tuple[float, float],
    c: tuple[float, float],
    d: tuple[float, float],
) -> bool:
    o1 = _orientation(a, b, c)
    o2 = _orientation(a, b, d)
    o3 = _orientation(c, d, a)
    o4 = _orientation(c, d, b)

    tolerance_ab = GEOMETRY_EPSILON * hypot(
        b[0] - a[0],
        b[1] - a[1],
    )
    tolerance_cd = GEOMETRY_EPSILON * hypot(
        d[0] - c[0],
        d[1] - c[1],
    )

    if (
        (o1 > tolerance_ab and o2 < -tolerance_ab) or (o1 < -tolerance_ab and o2 > tolerance_ab)
    ) and (
        (o3 > tolerance_cd and o4 < -tolerance_cd) or (o3 < -tolerance_cd and o4 > tolerance_cd)
    ):
        return True

    return (
        _point_on_segment(c, a, b)
        or _point_on_segment(d, a, b)
        or _point_on_segment(a, c, d)
        or _point_on_segment(b, c, d)
    )


def _point_segment_distance(
    point: tuple[float, float],
    start: tuple[float, float],
    end: tuple[float, float],
) -> float:
    dx = end[0] - start[0]
    dy = end[1] - start[1]
    length_squared = dx * dx + dy * dy

    projection = ((point[0] - start[0]) * dx + (point[1] - start[1]) * dy) / length_squared

    projection = max(0.0, min(1.0, projection))

    closest = (
        start[0] + projection * dx,
        start[1] + projection * dy,
    )

    return hypot(point[0] - closest[0], point[1] - closest[1])


def _segment_distance(
    a: tuple[float, float],
    b: tuple[float, float],
    c: tuple[float, float],
    d: tuple[float, float],
) -> float:
    if _segments_intersect(a, b, c, d):
        return 0.0

    return min(
        _point_segment_distance(a, c, d),
        _point_segment_distance(b, c, d),
        _point_segment_distance(c, a, b),
        _point_segment_distance(d, a, b),
    )


def _line_endpoints(
    geometry: DrawingGeometryPrimitive,
) -> tuple[tuple[float, float], tuple[float, float]]:
    return (
        (geometry.x1, geometry.y1),
        (geometry.x2, geometry.y2),
    )


def _rectangle_edges(
    geometry: DrawingGeometryPrimitive,
) -> list[
    tuple[
        tuple[float, float],
        tuple[float, float],
    ]
]:
    top_left = (geometry.x1, geometry.y1)
    top_right = (geometry.x2, geometry.y1)
    bottom_right = (geometry.x2, geometry.y2)
    bottom_left = (geometry.x1, geometry.y2)

    return [
        (top_left, top_right),
        (top_right, bottom_right),
        (bottom_right, bottom_left),
        (bottom_left, top_left),
    ]


def _line_rectangle_intersects(
    line: DrawingGeometryPrimitive,
    rectangle: DrawingGeometryPrimitive,
) -> bool:
    start, end = _line_endpoints(line)

    if (
        rectangle.x1 - GEOMETRY_EPSILON <= start[0] <= rectangle.x2 + GEOMETRY_EPSILON
        and rectangle.y1 - GEOMETRY_EPSILON <= start[1] <= rectangle.y2 + GEOMETRY_EPSILON
    ):
        return True

    if (
        rectangle.x1 - GEOMETRY_EPSILON <= end[0] <= rectangle.x2 + GEOMETRY_EPSILON
        and rectangle.y1 - GEOMETRY_EPSILON <= end[1] <= rectangle.y2 + GEOMETRY_EPSILON
    ):
        return True

    return any(
        _segments_intersect(start, end, edge_start, edge_end)
        for edge_start, edge_end in _rectangle_edges(rectangle)
    )


def _rectangles_intersect(
    first: DrawingGeometryPrimitive,
    second: DrawingGeometryPrimitive,
) -> bool:
    return (
        first.x1 <= second.x2 + GEOMETRY_EPSILON
        and first.x2 >= second.x1 - GEOMETRY_EPSILON
        and first.y1 <= second.y2 + GEOMETRY_EPSILON
        and first.y2 >= second.y1 - GEOMETRY_EPSILON
    )


def _geometries_intersect(
    first: DrawingGeometryPrimitive,
    second: DrawingGeometryPrimitive,
) -> bool:
    if first.geometry_type == "line" and second.geometry_type == "line":
        a, b = _line_endpoints(first)
        c, d = _line_endpoints(second)
        return _segments_intersect(a, b, c, d)

    if first.geometry_type == "line":
        return _line_rectangle_intersects(first, second)

    if second.geometry_type == "line":
        return _line_rectangle_intersects(second, first)

    return _rectangles_intersect(first, second)


def _endpoints_connected(
    first: DrawingGeometryPrimitive,
    second: DrawingGeometryPrimitive,
    tolerance: float,
) -> bool:
    if first.geometry_type != "line" or second.geometry_type != "line":
        return False

    first_points = _line_endpoints(first)
    second_points = _line_endpoints(second)

    return any(
        hypot(a[0] - b[0], a[1] - b[1]) <= tolerance for a in first_points for b in second_points
    )


def _rectangle_distance(
    first: DrawingGeometryPrimitive,
    second: DrawingGeometryPrimitive,
) -> float:
    gap_x = max(
        first.x1 - second.x2,
        second.x1 - first.x2,
        0.0,
    )
    gap_y = max(
        first.y1 - second.y2,
        second.y1 - first.y2,
        0.0,
    )

    return hypot(gap_x, gap_y)


def _geometry_distance(
    first: DrawingGeometryPrimitive,
    second: DrawingGeometryPrimitive,
) -> float:
    if _geometries_intersect(first, second):
        return 0.0

    if first.geometry_type == "rectangle" and second.geometry_type == "rectangle":
        return _rectangle_distance(first, second)

    if first.geometry_type == "line" and second.geometry_type == "line":
        a, b = _line_endpoints(first)
        c, d = _line_endpoints(second)
        return _segment_distance(a, b, c, d)

    if first.geometry_type == "line":
        line = first
        rectangle = second
    else:
        line = second
        rectangle = first

    start, end = _line_endpoints(line)

    return min(
        _segment_distance(start, end, edge_start, edge_end)
        for edge_start, edge_end in _rectangle_edges(rectangle)
    )


def _lines_aligned(
    first: DrawingGeometryPrimitive,
    second: DrawingGeometryPrimitive,
    angle_tolerance: float,
    distance_tolerance: float,
) -> bool:
    if first.geometry_type != "line" or second.geometry_type != "line":
        return False

    a, b = _line_endpoints(first)
    c, d = _line_endpoints(second)

    first_dx = b[0] - a[0]
    first_dy = b[1] - a[1]
    second_dx = d[0] - c[0]
    second_dy = d[1] - c[1]

    first_angle = degrees(atan2(first_dy, first_dx)) % 180.0
    second_angle = degrees(atan2(second_dy, second_dx)) % 180.0

    angle_difference = abs(first_angle - second_angle)
    angle_difference = min(angle_difference, 180.0 - angle_difference)

    if angle_difference > angle_tolerance:
        return False

    first_length = hypot(first_dx, first_dy)
    second_length = hypot(second_dx, second_dy)

    distances_from_first = (
        abs(_cross(first_dx, first_dy, point[0] - a[0], point[1] - a[1])) / first_length
        for point in (c, d)
    )

    distances_from_second = (
        abs(_cross(second_dx, second_dy, point[0] - c[0], point[1] - c[1])) / second_length
        for point in (a, b)
    )

    if max(*distances_from_first, *distances_from_second) > distance_tolerance:
        return False

    return not _geometries_intersect(first, second)


def _rectangle_contains_geometry(
    rectangle: DrawingGeometryPrimitive,
    geometry: DrawingGeometryPrimitive,
) -> bool:
    epsilon = GEOMETRY_EPSILON

    if geometry.geometry_type == "line":
        points = _line_endpoints(geometry)

        return all(
            rectangle.x1 - epsilon <= point[0] <= rectangle.x2 + epsilon
            and rectangle.y1 - epsilon <= point[1] <= rectangle.y2 + epsilon
            for point in points
        )

    return (
        rectangle.x1 - epsilon <= geometry.x1
        and rectangle.y1 - epsilon <= geometry.y1
        and rectangle.x2 + epsilon >= geometry.x2
        and rectangle.y2 + epsilon >= geometry.y2
    )


def _relationship_types(
    first: DrawingGeometryPrimitive,
    second: DrawingGeometryPrimitive,
    request: DrawingSpatialRelationshipRequest,
) -> list[str]:
    relationships = []

    intersects = _geometries_intersect(first, second)
    connected = _endpoints_connected(
        first,
        second,
        request.endpoint_tolerance,
    )

    endpoint_only_intersection = False

    if (
        intersects
        and connected
        and first.geometry_type == "line"
        and second.geometry_type == "line"
    ):
        a, b = _line_endpoints(first)
        c, d = _line_endpoints(second)

        shared_points = [
            point_a
            for point_a in (a, b)
            for point_b in (c, d)
            if hypot(
                point_a[0] - point_b[0],
                point_a[1] - point_b[1],
            )
            <= GEOMETRY_EPSILON
        ]

        unique_shared_points = []

        for point in shared_points:
            if not any(
                hypot(
                    point[0] - existing[0],
                    point[1] - existing[1],
                )
                <= GEOMETRY_EPSILON
                for existing in unique_shared_points
            ):
                unique_shared_points.append(point)

        has_additional_intersection = (
            len(unique_shared_points) != 1
            or any(
                _point_on_segment(point, a, b)
                and hypot(
                    point[0] - unique_shared_points[0][0],
                    point[1] - unique_shared_points[0][1],
                )
                > GEOMETRY_EPSILON
                for point in (c, d)
            )
            or any(
                _point_on_segment(point, c, d)
                and hypot(
                    point[0] - unique_shared_points[0][0],
                    point[1] - unique_shared_points[0][1],
                )
                > GEOMETRY_EPSILON
                for point in (a, b)
            )
        )

        endpoint_only_intersection = (
            len(unique_shared_points) == 1 and not has_additional_intersection
        )

    if intersects and not endpoint_only_intersection:
        relationships.append("intersects")

    if connected:
        relationships.append("connected")

    distance = _geometry_distance(first, second)

    if (
        not intersects
        and not connected
        and distance > request.endpoint_tolerance
        and distance <= request.proximity_threshold
    ):
        relationships.append("nearby")

    if _lines_aligned(
        first,
        second,
        request.line_angle_tolerance_degrees,
        request.alignment_distance,
    ):
        relationships.append("aligned")

    if (first.geometry_type == "rectangle" and _rectangle_contains_geometry(first, second)) or (
        second.geometry_type == "rectangle" and _rectangle_contains_geometry(second, first)
    ):
        relationships.append("contains")

    return relationships


def detect_drawing_spatial_relationships(
    request: DrawingSpatialRelationshipRequest,
) -> DrawingSpatialRelationshipResponse:
    """Detect deterministic spatial relationships between supplied geometries."""

    try:
        relationships = []
        relationship_count = 0
        geometries = request.geometries

        for index_a in range(len(geometries)):
            for index_b in range(index_a + 1, len(geometries)):
                first = geometries[index_a]
                second = geometries[index_b]

                for relationship_type in _relationship_types(
                    first,
                    second,
                    request,
                ):
                    relationship_count += 1

                    if len(relationships) < MAX_RETURNED_RELATIONSHIPS:
                        relationships.append(
                            DrawingSpatialRelationship(
                                geometry_index_a=index_a,
                                geometry_index_b=index_b,
                                relationship_type=relationship_type,
                            )
                        )

        return DrawingSpatialRelationshipResponse(
            page_number=request.page_number,
            geometry_count=len(geometries),
            relationship_count=relationship_count,
            relationships_truncated=(relationship_count > MAX_RETURNED_RELATIONSHIPS),
            relationships=relationships,
        )

    except Exception as exc:
        raise DrawingSpatialRelationshipError(
            "Unable to detect drawing spatial relationships."
        ) from exc
