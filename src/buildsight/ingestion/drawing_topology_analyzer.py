from buildsight.ingestion.drawing_spatial_relationship_detector import (
    _endpoints_connected,
    _geometries_intersect,
)
from buildsight.ingestion.schemas import (
    DrawingTopologyGroup,
    DrawingTopologyRequest,
    DrawingTopologyResponse,
)


class DrawingTopologyError(Exception):
    """Raised when drawing topology analysis fails."""


def analyze_drawing_topology(
    request: DrawingTopologyRequest,
) -> DrawingTopologyResponse:
    """Group connected drawing geometries deterministically."""

    try:
        geometries = request.geometries
        geometry_count = len(geometries)

        parents = list(range(geometry_count))

        def find(index: int) -> int:
            while parents[index] != index:
                parents[index] = parents[parents[index]]
                index = parents[index]

            return index

        def union(first: int, second: int) -> None:
            root_first = find(first)
            root_second = find(second)

            if root_first == root_second:
                return

            if root_first < root_second:
                parents[root_second] = root_first
            else:
                parents[root_first] = root_second

        for index_a in range(geometry_count):
            for index_b in range(index_a + 1, geometry_count):
                first = geometries[index_a]
                second = geometries[index_b]

                if _geometries_intersect(first, second) or _endpoints_connected(
                    first,
                    second,
                    request.endpoint_tolerance,
                ):
                    union(index_a, index_b)

        grouped_indices: dict[int, list[int]] = {}

        for index in range(geometry_count):
            root = find(index)
            grouped_indices.setdefault(root, []).append(index)

        groups = [
            DrawingTopologyGroup(
                group_id=group_id,
                geometry_indices=indices,
            )
            for group_id, indices in enumerate(grouped_indices.values())
        ]

        isolated_indices = [
            group.geometry_indices[0] for group in groups if len(group.geometry_indices) == 1
        ]

        return DrawingTopologyResponse(
            page_number=request.page_number,
            geometry_count=geometry_count,
            group_count=len(groups),
            isolated_geometry_count=len(isolated_indices),
            groups=groups,
            isolated_geometry_indices=isolated_indices,
        )

    except Exception as exc:
        raise DrawingTopologyError("Unable to analyze drawing topology.") from exc
