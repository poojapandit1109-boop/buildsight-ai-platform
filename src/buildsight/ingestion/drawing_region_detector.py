from math import atan2, hypot

from buildsight.ingestion.schemas import (
    DrawingEnclosedRegion,
    DrawingRegionRequest,
    DrawingRegionResponse,
)


class DrawingRegionDetectionError(Exception):
    """Raised when enclosed-region detection fails."""


def _cross(
    first: tuple[float, float],
    second: tuple[float, float],
) -> float:
    return first[0] * second[1] - first[1] * second[0]


def _subtract(
    first: tuple[float, float],
    second: tuple[float, float],
) -> tuple[float, float]:
    return first[0] - second[0], first[1] - second[1]


def _distance(
    first: tuple[float, float],
    second: tuple[float, float],
) -> float:
    return hypot(first[0] - second[0], first[1] - second[1])


def _segments_from_request(request: DrawingRegionRequest):
    segments = []

    for index, geometry in enumerate(request.geometries):
        if geometry.geometry_type == "line":
            segments.append(
                (
                    (geometry.x1, geometry.y1),
                    (geometry.x2, geometry.y2),
                    index,
                )
            )
        else:
            corners = [
                (geometry.x1, geometry.y1),
                (geometry.x2, geometry.y1),
                (geometry.x2, geometry.y2),
                (geometry.x1, geometry.y2),
            ]

            for position in range(4):
                segments.append(
                    (
                        corners[position],
                        corners[(position + 1) % 4],
                        index,
                    )
                )

    return segments


def _parameter_on_segment(
    point: tuple[float, float],
    start: tuple[float, float],
    end: tuple[float, float],
) -> float:
    dx = end[0] - start[0]
    dy = end[1] - start[1]

    if abs(dx) >= abs(dy):
        return (point[0] - start[0]) / dx

    return (point[1] - start[1]) / dy


def _point_on_segment(
    point: tuple[float, float],
    start: tuple[float, float],
    end: tuple[float, float],
    tolerance: float,
) -> bool:
    direction = _subtract(end, start)
    relative = _subtract(point, start)
    length = hypot(*direction)

    if length == 0:
        return False

    if abs(_cross(direction, relative)) > tolerance * length:
        return False

    projection = (
        relative[0] * direction[0] + relative[1] * direction[1]
    ) / (length * length)

    return -tolerance / length <= projection <= 1 + tolerance / length


def _intersection_points(
    first_start: tuple[float, float],
    first_end: tuple[float, float],
    second_start: tuple[float, float],
    second_end: tuple[float, float],
    tolerance: float,
) -> list[tuple[float, float]]:
    first_direction = _subtract(first_end, first_start)
    second_direction = _subtract(second_end, second_start)
    offset = _subtract(second_start, first_start)

    denominator = _cross(first_direction, second_direction)
    scale = max(
        hypot(*first_direction),
        hypot(*second_direction),
        1.0,
    )
    epsilon = max(tolerance, 1e-9) * scale

    if abs(denominator) > epsilon:
        first_parameter = _cross(offset, second_direction) / denominator
        second_parameter = _cross(offset, first_direction) / denominator

        first_length = hypot(*first_direction)
        second_length = hypot(*second_direction)

        first_margin = tolerance / max(first_length, 1e-9)
        second_margin = tolerance / max(second_length, 1e-9)

        if (
            -first_margin <= first_parameter <= 1 + first_margin
            and -second_margin <= second_parameter <= 1 + second_margin
        ):
            return [
                (
                    first_start[0] + first_parameter * first_direction[0],
                    first_start[1] + first_parameter * first_direction[1],
                )
            ]

        return []

    if abs(_cross(offset, first_direction)) > epsilon:
        return []

    candidates = []

    for point in (
        first_start,
        first_end,
        second_start,
        second_end,
    ):
        if (
            _point_on_segment(point, first_start, first_end, tolerance)
            and _point_on_segment(point, second_start, second_end, tolerance)
        ):
            candidates.append(point)

    return candidates


def _node_key(
    point: tuple[float, float],
    tolerance: float,
) -> tuple[float, float]:
    quantum = max(tolerance, 1e-9)

    return (
        round(point[0] / quantum) * quantum,
        round(point[1] / quantum) * quantum,
    )


def _build_graph(request: DrawingRegionRequest):
    segments = _segments_from_request(request)
    split_points = [
        {start, end}
        for start, end, _ in segments
    ]

    tolerance = request.endpoint_tolerance

    for first_index in range(len(segments)):
        first_start, first_end, _ = segments[first_index]

        for second_index in range(first_index + 1, len(segments)):
            second_start, second_end, _ = segments[second_index]

            intersections = _intersection_points(
                first_start,
                first_end,
                second_start,
                second_end,
                tolerance,
            )

            split_points[first_index].update(intersections)
            split_points[second_index].update(intersections)

    adjacency: dict[tuple[float, float], set[tuple[float, float]]] = {}
    edge_sources: dict[
        tuple[tuple[float, float], tuple[float, float]],
        set[int],
    ] = {}

    for segment_index, (start, end, geometry_index) in enumerate(segments):
        points = sorted(
            split_points[segment_index],
            key=lambda point: _parameter_on_segment(point, start, end),
        )

        for first, second in zip(points, points[1:], strict=False):
            node_first = _node_key(first, tolerance)
            node_second = _node_key(second, tolerance)

            if node_first == node_second:
                continue

            edge = tuple(sorted((node_first, node_second)))

            adjacency.setdefault(node_first, set()).add(node_second)
            adjacency.setdefault(node_second, set()).add(node_first)

            edge_sources.setdefault(edge, set()).add(geometry_index)

    return adjacency, edge_sources


def _polygon_measurements(vertices):
    twice_area = 0.0
    perimeter = 0.0

    for index, first in enumerate(vertices):
        second = vertices[(index + 1) % len(vertices)]

        twice_area += _cross(first, second)
        perimeter += _distance(first, second)

    return abs(twice_area) / 2.0, perimeter, twice_area


def _extract_faces(adjacency, edge_sources):
    ordered_neighbors = {
        node: sorted(
            neighbors,
            key=lambda neighbor: atan2(
                neighbor[1] - node[1],
                neighbor[0] - node[0],
            ),
        )
        for node, neighbors in adjacency.items()
    }

    visited = set()
    faces = []

    for start_node, neighbors in ordered_neighbors.items():
        for next_node in neighbors:
            directed_edge = (start_node, next_node)

            if directed_edge in visited:
                continue

            current = directed_edge
            vertices = []
            face_edges = set()

            for _ in range(max(1, len(edge_sources) * 2 + 1)):
                if current in visited:
                    break

                visited.add(current)

                first, second = current
                vertices.append(first)
                face_edges.add(tuple(sorted(current)))

                outgoing = ordered_neighbors[second]
                reverse_index = outgoing.index(first)

                next_index = (reverse_index - 1) % len(outgoing)
                current = (second, outgoing[next_index])

                if current == directed_edge:
                    area, perimeter, signed_area = _polygon_measurements(
                        vertices
                    )

                    if signed_area > 0 and area > 1e-12:
                        source_indices = sorted(
                            {
                                source
                                for edge in face_edges
                                for source in edge_sources.get(edge, set())
                            }
                        )

                        faces.append(
                            (
                                vertices,
                                source_indices,
                                area,
                                perimeter,
                            )
                        )

                    break

    return faces


def detect_drawing_regions(
    request: DrawingRegionRequest,
) -> DrawingRegionResponse:
    """Detect bounded geometric faces using planar graph traversal."""

    try:
        adjacency, edge_sources = _build_graph(request)
        faces = _extract_faces(adjacency, edge_sources)

        faces.sort(
            key=lambda face: (
                round(face[2], 9),
                tuple(face[0]),
            )
        )

        regions = [
            DrawingEnclosedRegion(
                region_id=index,
                geometry_indices=geometry_indices,
                vertices=vertices,
                area=area,
                perimeter=perimeter,
            )
            for index, (vertices, geometry_indices, area, perimeter)
            in enumerate(faces)
        ]

        return DrawingRegionResponse(
            page_number=request.page_number,
            geometry_count=len(request.geometries),
            region_count=len(regions),
            regions=regions,
        )

    except Exception as exc:
        raise DrawingRegionDetectionError(
            "Unable to detect enclosed drawing regions."
        ) from exc
