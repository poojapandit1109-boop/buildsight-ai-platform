import pytest

from buildsight.ingestion.drawing_geometry_analyzer import (
    analyze_drawing_geometry,
)
from buildsight.ingestion.schemas import DrawingGeometryExtractionRequest


def test_analyze_horizontal_line_length():
    request = DrawingGeometryExtractionRequest(
        page_number=1,
        geometries=[
            {
                "geometry_type": "line",
                "x1": 10,
                "y1": 20,
                "x2": 100,
                "y2": 20,
            }
        ],
    )

    result = analyze_drawing_geometry(request)

    assert result.page_number == 1
    assert result.geometry_count == 1
    assert result.line_count == 1
    assert result.rectangle_count == 0
    assert result.geometries[0].length == pytest.approx(90.0)
    assert result.measurement_unit == "drawing_units"


def test_analyze_diagonal_line_length():
    request = DrawingGeometryExtractionRequest(
        page_number=1,
        geometries=[
            {
                "geometry_type": "line",
                "x1": 0,
                "y1": 0,
                "x2": 3,
                "y2": 4,
            }
        ],
    )

    result = analyze_drawing_geometry(request)

    assert result.geometries[0].length == pytest.approx(5.0)
    assert result.total_line_length == pytest.approx(5.0)


def test_analyze_rectangle_dimensions_area_and_perimeter():
    request = DrawingGeometryExtractionRequest(
        page_number=2,
        geometries=[
            {
                "geometry_type": "rectangle",
                "x1": 10,
                "y1": 20,
                "x2": 110,
                "y2": 70,
            }
        ],
    )

    result = analyze_drawing_geometry(request)

    rectangle = result.geometries[0]

    assert rectangle.width == pytest.approx(100.0)
    assert rectangle.height == pytest.approx(50.0)
    assert rectangle.area == pytest.approx(5000.0)
    assert rectangle.perimeter == pytest.approx(300.0)
    assert result.total_rectangle_area == pytest.approx(5000.0)
    assert result.total_rectangle_perimeter == pytest.approx(300.0)


def test_analyze_multiple_geometry_primitives_and_totals():
    request = DrawingGeometryExtractionRequest(
        page_number=3,
        geometries=[
            {
                "geometry_type": "line",
                "x1": 0,
                "y1": 0,
                "x2": 3,
                "y2": 4,
            },
            {
                "geometry_type": "line",
                "x1": 0,
                "y1": 0,
                "x2": 6,
                "y2": 8,
            },
            {
                "geometry_type": "rectangle",
                "x1": 0,
                "y1": 0,
                "x2": 10,
                "y2": 5,
            },
            {
                "geometry_type": "rectangle",
                "x1": 20,
                "y1": 20,
                "x2": 30,
                "y2": 30,
            },
        ],
    )

    result = analyze_drawing_geometry(request)

    assert result.geometry_count == 4
    assert result.line_count == 2
    assert result.rectangle_count == 2
    assert result.total_line_length == pytest.approx(15.0)
    assert result.total_rectangle_area == pytest.approx(150.0)
    assert result.total_rectangle_perimeter == pytest.approx(70.0)
    assert len(result.geometries) == 4


def test_analyze_negative_coordinates():
    request = DrawingGeometryExtractionRequest(
        page_number=1,
        geometries=[
            {
                "geometry_type": "rectangle",
                "x1": -20,
                "y1": -10,
                "x2": 20,
                "y2": 10,
            }
        ],
    )

    result = analyze_drawing_geometry(request)

    rectangle = result.geometries[0]

    assert rectangle.width == pytest.approx(40.0)
    assert rectangle.height == pytest.approx(20.0)
    assert rectangle.area == pytest.approx(800.0)


def test_analyze_preserves_geometry_order():
    request = DrawingGeometryExtractionRequest(
        page_number=1,
        geometries=[
            {
                "geometry_type": "rectangle",
                "x1": 0,
                "y1": 0,
                "x2": 10,
                "y2": 10,
            },
            {
                "geometry_type": "line",
                "x1": 0,
                "y1": 0,
                "x2": 3,
                "y2": 4,
            },
        ],
    )

    result = analyze_drawing_geometry(request)

    assert result.geometries[0].geometry_type == "rectangle"
    assert result.geometries[1].geometry_type == "line"
