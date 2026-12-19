from buildsight.ingestion.drawing_spatial_relationship_detector import (
    detect_drawing_spatial_relationships,
)
from buildsight.ingestion.schemas import DrawingSpatialRelationshipRequest


def line(x1, y1, x2, y2):
    return {
        "geometry_type": "line",
        "x1": x1,
        "y1": y1,
        "x2": x2,
        "y2": y2,
    }


def rectangle(x1, y1, x2, y2):
    return {
        "geometry_type": "rectangle",
        "x1": x1,
        "y1": y1,
        "x2": x2,
        "y2": y2,
    }


def detect(geometries, **options):
    request = DrawingSpatialRelationshipRequest(
        page_number=1,
        geometries=geometries,
        **options,
    )
    return detect_drawing_spatial_relationships(request)


def relationship_types(response, index_a=0, index_b=1):
    return {
        item.relationship_type
        for item in response.relationships
        if item.geometry_index_a == index_a and item.geometry_index_b == index_b
    }


def test_detects_crossing_line_intersection():
    response = detect(
        [
            line(0, 0, 100, 100),
            line(0, 100, 100, 0),
        ]
    )

    assert relationship_types(response) == {"intersects"}


def test_detects_shared_line_endpoint_as_connected():
    response = detect(
        [
            line(0, 0, 100, 0),
            line(100, 0, 100, 100),
        ]
    )

    assert relationship_types(response) == {"connected"}


def test_detects_endpoint_connection_within_tolerance():
    response = detect(
        [
            line(0, 0, 100, 0),
            line(100.0005, 0, 200, 0),
        ],
        endpoint_tolerance=0.001,
    )

    assert "connected" in relationship_types(response)
    assert "intersects" not in relationship_types(response)


def test_detects_nearby_parallel_lines():
    response = detect(
        [
            line(0, 0, 100, 0),
            line(0, 5, 100, 5),
        ],
        proximity_threshold=10,
        alignment_distance=1,
    )

    assert relationship_types(response) == {"nearby"}


def test_detects_aligned_disjoint_collinear_lines():
    response = detect(
        [
            line(0, 0, 50, 0),
            line(60, 0, 100, 0),
        ],
        proximity_threshold=5,
        alignment_distance=1,
    )

    assert relationship_types(response) == {"aligned"}


def test_rejects_lines_outside_alignment_distance():
    response = detect(
        [
            line(0, 0, 100, 0),
            line(0, 5, 100, 5),
        ],
        proximity_threshold=10,
        alignment_distance=1,
    )

    assert "aligned" not in relationship_types(response)


def test_detects_rectangle_containing_line():
    response = detect(
        [
            rectangle(0, 0, 100, 100),
            line(20, 20, 80, 80),
        ]
    )

    assert "contains" in relationship_types(response)


def test_detects_rectangle_containing_another_rectangle():
    response = detect(
        [
            rectangle(0, 0, 200, 200),
            rectangle(20, 20, 80, 80),
        ]
    )

    assert "contains" in relationship_types(response)


def test_detects_overlapping_rectangles():
    response = detect(
        [
            rectangle(0, 0, 100, 100),
            rectangle(50, 50, 150, 150),
        ]
    )

    assert "intersects" in relationship_types(response)


def test_detects_touching_rectangle_boundaries():
    response = detect(
        [
            rectangle(0, 0, 100, 100),
            rectangle(100, 0, 200, 100),
        ]
    )

    assert "intersects" in relationship_types(response)


def test_detects_line_crossing_rectangle():
    response = detect(
        [
            line(-10, 50, 110, 50),
            rectangle(0, 0, 100, 100),
        ]
    )

    assert "intersects" in relationship_types(response)


def test_detects_nearby_line_and_rectangle():
    response = detect(
        [
            line(-10, 50, -5, 50),
            rectangle(0, 0, 100, 100),
        ],
        proximity_threshold=10,
    )

    assert relationship_types(response) == {"nearby"}


def test_ignores_geometries_outside_all_thresholds():
    response = detect(
        [
            line(0, 0, 10, 0),
            line(100, 100, 110, 100),
        ],
        proximity_threshold=5,
        alignment_distance=1,
    )

    assert response.relationship_count == 0
    assert response.relationships == []


def test_preserves_original_geometry_indices():
    response = detect(
        [
            line(0, 0, 10, 0),
            line(100, 100, 110, 100),
            line(0, 0, 100, 100),
            line(0, 100, 100, 0),
        ]
    )

    assert response.geometry_count == 4
    assert any(
        item.geometry_index_a == 2
        and item.geometry_index_b == 3
        and item.relationship_type == "intersects"
        for item in response.relationships
    )


def test_relationship_results_have_deterministic_order():
    geometries = [
        line(0, 0, 100, 0),
        line(100, 0, 200, 0),
        line(0, 5, 100, 5),
    ]

    first = detect(geometries)
    second = detect(geometries)

    assert first.relationships == second.relationships


def test_caps_returned_relationships_and_reports_full_count():
    geometries = [rectangle(0, 0, 100, 100)] * 300

    response = detect(geometries)

    assert response.geometry_count == 300
    assert response.relationship_count > 20_000
    assert len(response.relationships) == 20_000
    assert response.relationships_truncated is True


def test_reports_page_and_geometry_counts():
    response = detect(
        [
            line(0, 0, 100, 0),
            line(100, 0, 200, 0),
        ]
    )

    assert response.page_number == 1
    assert response.geometry_count == 2
    assert response.relationship_count == 1
    assert response.relationships_truncated is False


def test_rejects_lines_that_diverge_beyond_alignment_distance():
    response = detect(
        [
            line(0, 0, 10, 0),
            line(0, 0.1, 1000, 10),
        ],
        line_angle_tolerance_degrees=2,
        alignment_distance=1,
        proximity_threshold=10,
    )

    assert "aligned" not in relationship_types(response)


def test_short_diagonal_segments_do_not_false_intersect():
    response = detect(
        [
            line(0, 0, 0.000001, 0.000001),
            line(0, 0.000001, 0.0000001, 0.000001),
        ],
        proximity_threshold=0.00001,
    )

    assert "intersects" not in relationship_types(response)


def test_detects_interior_crossing_even_when_endpoints_are_near():
    response = detect(
        [
            line(0, 0, 10, 0),
            line(0, 0.0000005, 10, -1),
        ],
        endpoint_tolerance=0.000001,
    )

    types = relationship_types(response)

    assert "connected" in types
    assert "intersects" in types
