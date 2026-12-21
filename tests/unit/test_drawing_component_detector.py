import pytest

from buildsight.ingestion.drawing_component_detector import (
    detect_drawing_components,
)
from buildsight.ingestion.schemas import DrawingComponentDetectionRequest


def test_detects_horizontal_wall_axis_candidate():
    request = DrawingComponentDetectionRequest(
        page_number=1,
        geometries=[
            {
                "geometry_type": "line",
                "x1": 0,
                "y1": 0,
                "x2": 200,
                "y2": 0,
            }
        ],
    )

    response = detect_drawing_components(request)

    assert response.geometry_count == 1
    assert response.candidate_count == 1

    candidate = response.candidates[0]

    assert candidate.geometry_index == 0
    assert candidate.candidate_type == "wall_axis_candidate"
    assert candidate.geometry_type == "line"
    assert candidate.orientation == "horizontal"
    assert candidate.length == pytest.approx(200.0)
    assert "length_meets_minimum" in candidate.evidence
    assert "horizontal_orientation" in candidate.evidence


def test_detects_vertical_wall_axis_candidate():
    request = DrawingComponentDetectionRequest(
        page_number=1,
        geometries=[
            {
                "geometry_type": "line",
                "x1": 50,
                "y1": 10,
                "x2": 50,
                "y2": 210,
            }
        ],
    )

    response = detect_drawing_components(request)

    assert response.candidate_count == 1
    assert response.candidates[0].orientation == "vertical"
    assert "vertical_orientation" in response.candidates[0].evidence


def test_ignores_diagonal_line():
    request = DrawingComponentDetectionRequest(
        page_number=1,
        geometries=[
            {
                "geometry_type": "line",
                "x1": 0,
                "y1": 0,
                "x2": 200,
                "y2": 200,
            }
        ],
    )

    response = detect_drawing_components(request)

    assert response.geometry_count == 1
    assert response.candidate_count == 0
    assert response.candidates == []


def test_ignores_line_below_minimum_length():
    request = DrawingComponentDetectionRequest(
        page_number=1,
        geometries=[
            {
                "geometry_type": "line",
                "x1": 0,
                "y1": 0,
                "x2": 99,
                "y2": 0,
            }
        ],
        minimum_wall_axis_length=100,
    )

    response = detect_drawing_components(request)

    assert response.candidate_count == 0


def test_detects_rectangular_feature_candidate():
    request = DrawingComponentDetectionRequest(
        page_number=2,
        geometries=[
            {
                "geometry_type": "rectangle",
                "x1": 10,
                "y1": 20,
                "x2": 210,
                "y2": 120,
            }
        ],
    )

    response = detect_drawing_components(request)

    assert response.page_number == 2
    assert response.candidate_count == 1

    candidate = response.candidates[0]

    assert candidate.geometry_index == 0
    assert candidate.candidate_type == "rectangular_feature_candidate"
    assert candidate.geometry_type == "rectangle"
    assert candidate.area == pytest.approx(20000.0)
    assert candidate.aspect_ratio == pytest.approx(2.0)
    assert candidate.evidence == ["area_meets_minimum"]


def test_ignores_rectangle_below_minimum_area():
    request = DrawingComponentDetectionRequest(
        page_number=1,
        geometries=[
            {
                "geometry_type": "rectangle",
                "x1": 0,
                "y1": 0,
                "x2": 9,
                "y2": 9,
            }
        ],
        minimum_rectangle_area=100,
    )

    response = detect_drawing_components(request)

    assert response.candidate_count == 0


def test_preserves_original_geometry_indices():
    request = DrawingComponentDetectionRequest(
        page_number=1,
        geometries=[
            {
                "geometry_type": "line",
                "x1": 0,
                "y1": 0,
                "x2": 10,
                "y2": 10,
            },
            {
                "geometry_type": "line",
                "x1": 0,
                "y1": 0,
                "x2": 200,
                "y2": 0,
            },
            {
                "geometry_type": "rectangle",
                "x1": 0,
                "y1": 0,
                "x2": 20,
                "y2": 20,
            },
        ],
    )

    response = detect_drawing_components(request)

    assert response.geometry_count == 3
    assert response.candidate_count == 2
    assert [item.geometry_index for item in response.candidates] == [1, 2]


def test_supports_custom_line_angle_tolerance():
    request = DrawingComponentDetectionRequest(
        page_number=1,
        geometries=[
            {
                "geometry_type": "line",
                "x1": 0,
                "y1": 0,
                "x2": 200,
                "y2": 10,
            }
        ],
        line_angle_tolerance_degrees=5,
    )

    response = detect_drawing_components(request)

    assert response.candidate_count == 1
    assert response.candidates[0].orientation == "horizontal"


def test_empty_candidate_result_is_consistent():
    request = DrawingComponentDetectionRequest(
        page_number=1,
        geometries=[
            {
                "geometry_type": "line",
                "x1": 0,
                "y1": 0,
                "x2": 10,
                "y2": 10,
            }
        ],
    )

    response = detect_drawing_components(request)

    assert response.candidate_count == 0
    assert response.candidate_count == len(response.candidates)


def test_accepts_line_at_exact_minimum_length():
    request = DrawingComponentDetectionRequest(
        page_number=1,
        geometries=[
            {
                "geometry_type": "line",
                "x1": 0,
                "y1": 0,
                "x2": 100,
                "y2": 0,
            }
        ],
        minimum_wall_axis_length=100,
    )

    response = detect_drawing_components(request)

    assert response.candidate_count == 1
    assert response.candidates[0].length == pytest.approx(100.0)


def test_accepts_line_at_exact_angle_tolerance():
    request = DrawingComponentDetectionRequest(
        page_number=1,
        geometries=[
            {
                "geometry_type": "line",
                "x1": 0,
                "y1": 0,
                "x2": 200,
                "y2": 200,
            }
        ],
        minimum_wall_axis_length=100,
        line_angle_tolerance_degrees=45,
    )

    response = detect_drawing_components(request)

    assert response.candidate_count == 1
    assert response.candidates[0].orientation == "horizontal"


def test_accepts_rectangle_at_exact_minimum_area():
    request = DrawingComponentDetectionRequest(
        page_number=1,
        geometries=[
            {
                "geometry_type": "rectangle",
                "x1": 0,
                "y1": 0,
                "x2": 10,
                "y2": 10,
            }
        ],
        minimum_rectangle_area=100,
    )

    response = detect_drawing_components(request)

    assert response.candidate_count == 1
    assert response.candidates[0].area == pytest.approx(100.0)


def test_supports_tall_rectangular_feature():
    request = DrawingComponentDetectionRequest(
        page_number=1,
        geometries=[
            {
                "geometry_type": "rectangle",
                "x1": 0,
                "y1": 0,
                "x2": 10,
                "y2": 20,
            }
        ],
        minimum_rectangle_area=100,
    )

    response = detect_drawing_components(request)

    assert response.candidate_count == 1
    assert response.candidates[0].aspect_ratio == pytest.approx(0.5)
