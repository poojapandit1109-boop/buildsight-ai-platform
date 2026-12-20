from buildsight.ingestion.drawing_topology_analyzer import (
    analyze_drawing_topology,
)
from buildsight.ingestion.schemas import (
    DrawingGeometryPrimitive,
    DrawingTopologyRequest,
)


def line(x1, y1, x2, y2):
    return DrawingGeometryPrimitive(
        geometry_type="line",
        x1=x1,
        y1=y1,
        x2=x2,
        y2=y2,
    )


def rectangle(x1, y1, x2, y2):
    return DrawingGeometryPrimitive(
        geometry_type="rectangle",
        x1=x1,
        y1=y1,
        x2=x2,
        y2=y2,
    )


def analyze(geometries, endpoint_tolerance=1e-6):
    return analyze_drawing_topology(
        DrawingTopologyRequest(
            page_number=1,
            geometries=geometries,
            endpoint_tolerance=endpoint_tolerance,
        )
    )


def test_single_geometry_is_isolated():
    result = analyze([line(0, 0, 10, 0)])

    assert result.geometry_count == 1
    assert result.group_count == 1
    assert result.groups[0].geometry_indices == [0]
    assert result.isolated_geometry_indices == [0]
    assert result.isolated_geometry_count == 1


def test_connected_lines_form_one_group():
    result = analyze(
        [
            line(0, 0, 10, 0),
            line(10, 0, 10, 10),
        ]
    )

    assert result.group_count == 1
    assert result.groups[0].geometry_indices == [0, 1]
    assert result.isolated_geometry_count == 0


def test_transitive_connections_form_one_group():
    result = analyze(
        [
            line(0, 0, 10, 0),
            line(10, 0, 20, 0),
            line(20, 0, 30, 0),
        ]
    )

    assert result.group_count == 1
    assert result.groups[0].geometry_indices == [0, 1, 2]


def test_crossing_lines_form_one_group():
    result = analyze(
        [
            line(0, 5, 10, 5),
            line(5, 0, 5, 10),
        ]
    )

    assert result.group_count == 1
    assert result.groups[0].geometry_indices == [0, 1]


def test_disconnected_geometries_are_isolated():
    result = analyze(
        [
            line(0, 0, 10, 0),
            line(0, 20, 10, 20),
        ]
    )

    assert result.group_count == 2
    assert result.isolated_geometry_indices == [0, 1]


def test_multiple_groups_and_isolated_geometry():
    result = analyze(
        [
            line(0, 0, 10, 0),
            line(10, 0, 20, 0),
            line(100, 0, 110, 0),
            line(110, 0, 120, 0),
            line(200, 0, 210, 0),
        ]
    )

    assert result.group_count == 3
    assert result.groups[0].geometry_indices == [0, 1]
    assert result.groups[1].geometry_indices == [2, 3]
    assert result.groups[2].geometry_indices == [4]
    assert result.isolated_geometry_indices == [4]


def test_endpoint_tolerance_connects_small_gap():
    result = analyze(
        [
            line(0, 0, 10, 0),
            line(10.05, 0, 20, 0),
        ],
        endpoint_tolerance=0.1,
    )

    assert result.group_count == 1


def test_gap_outside_tolerance_remains_disconnected():
    result = analyze(
        [
            line(0, 0, 10, 0),
            line(10.2, 0, 20, 0),
        ],
        endpoint_tolerance=0.1,
    )

    assert result.group_count == 2
    assert result.isolated_geometry_count == 2


def test_nearby_parallel_lines_remain_separate():
    result = analyze(
        [
            line(0, 0, 10, 0),
            line(0, 1, 10, 1),
        ]
    )

    assert result.group_count == 2


def test_line_inside_rectangle_joins_group():
    result = analyze(
        [
            rectangle(0, 0, 20, 20),
            line(5, 5, 15, 5),
        ]
    )

    assert result.group_count == 1
    assert result.groups[0].geometry_indices == [0, 1]


def test_overlapping_rectangles_form_one_group():
    result = analyze(
        [
            rectangle(0, 0, 10, 10),
            rectangle(5, 5, 15, 15),
        ]
    )

    assert result.group_count == 1


def test_touching_rectangles_form_one_group():
    result = analyze(
        [
            rectangle(0, 0, 10, 10),
            rectangle(10, 0, 20, 10),
        ]
    )

    assert result.group_count == 1


def test_group_order_is_deterministic():
    result = analyze(
        [
            line(0, 0, 10, 0),
            line(100, 0, 110, 0),
            line(10, 0, 20, 0),
        ]
    )

    assert result.groups[0].group_id == 0
    assert result.groups[0].geometry_indices == [0, 2]
    assert result.groups[1].group_id == 1
    assert result.groups[1].geometry_indices == [1]
    assert result.isolated_geometry_indices == [1]


def test_duplicate_lines_form_one_group():
    result = analyze(
        [
            line(0, 0, 10, 0),
            line(10, 0, 0, 0),
        ]
    )

    assert result.group_count == 1
    assert result.isolated_geometry_count == 0
