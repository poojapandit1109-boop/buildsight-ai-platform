import math
from pathlib import Path

import pytest

from buildsight import native_geometry
from buildsight.native_geometry import (
    LineSegment2D,
    Point2D,
    Rectangle2D,
    distance,
    distance_batch,
    rectangle_area,
    rectangle_area_batch,
    rectangle_perimeter,
    rectangle_perimeter_batch,
    segment_length,
    segment_length_batch,
)

_DLL_PATH = (
    Path(__file__).resolve().parents[2]
    / "cpp"
    / "build"
    / "buildsight_geometry.dll"
)

pytestmark = pytest.mark.skipif(
    not _DLL_PATH.is_file(),
    reason="BuildSight native geometry DLL has not been built.",
)


def test_loads_native_geometry_library():
    library = native_geometry._get_library()

    assert library is not None


def test_calculates_point_distance():
    result = distance(
        Point2D(0.0, 0.0),
        Point2D(3.0, 4.0),
    )

    assert result == pytest.approx(5.0)


def test_distance_is_symmetric():
    first = Point2D(2.0, 3.0)
    second = Point2D(8.0, 11.0)

    assert distance(first, second) == pytest.approx(
        distance(second, first)
    )


def test_rejects_nan_coordinates():
    with pytest.raises(ValueError, match="rejected the input"):
        distance(
            Point2D(math.nan, 0.0),
            Point2D(3.0, 4.0),
        )


def test_rejects_coordinates_outside_supported_limit():
    with pytest.raises(ValueError, match="rejected the input"):
        distance(
            Point2D(1_000_001.0, 0.0),
            Point2D(3.0, 4.0),
        )


def test_calculates_line_segment_length():
    result = segment_length(
        LineSegment2D(
            Point2D(0.0, 0.0),
            Point2D(3.0, 4.0),
        )
    )

    assert result == pytest.approx(5.0)


def test_rejects_zero_length_segment():
    with pytest.raises(ValueError, match="rejected the input"):
        segment_length(
            LineSegment2D(
                Point2D(2.0, 2.0),
                Point2D(2.0, 2.0),
            )
        )


def test_calculates_rectangle_area():
    result = rectangle_area(
        Rectangle2D(
            Point2D(0.0, 0.0),
            Point2D(10.0, 5.0),
        )
    )

    assert result == pytest.approx(50.0)


def test_calculates_rectangle_perimeter():
    result = rectangle_perimeter(
        Rectangle2D(
            Point2D(0.0, 0.0),
            Point2D(10.0, 5.0),
        )
    )

    assert result == pytest.approx(30.0)


def test_rejects_invalid_rectangle():
    with pytest.raises(ValueError, match="rejected the input"):
        rectangle_area(
            Rectangle2D(
                Point2D(0.0, 0.0),
                Point2D(0.0, 5.0),
            )
        )


def test_python_geometry_models_are_immutable():
    point = Point2D(1.0, 2.0)

    with pytest.raises(AttributeError):
        point.x = 10.0


def test_calculates_point_distances_in_batch():
    first = [
        Point2D(0.0, 0.0),
        Point2D(1.0, 1.0),
        Point2D(-3.0, -4.0),
    ]
    second = [
        Point2D(3.0, 4.0),
        Point2D(4.0, 5.0),
        Point2D(0.0, 0.0),
    ]

    assert distance_batch(first, second) == pytest.approx(
        [5.0, 5.0, 5.0]
    )


def test_rejects_mismatched_distance_batch_lengths():
    with pytest.raises(ValueError, match="equal lengths"):
        distance_batch(
            [Point2D(0.0, 0.0)],
            [
                Point2D(3.0, 4.0),
                Point2D(1.0, 1.0),
            ],
        )


def test_calculates_segment_lengths_in_batch():
    segments = [
        LineSegment2D(Point2D(0.0, 0.0), Point2D(3.0, 4.0)),
        LineSegment2D(Point2D(0.0, 0.0), Point2D(5.0, 12.0)),
        LineSegment2D(Point2D(1.0, 1.0), Point2D(1.0, 4.0)),
    ]

    assert segment_length_batch(segments) == pytest.approx(
        [5.0, 13.0, 3.0]
    )


def test_calculates_rectangle_areas_in_batch():
    rectangles = [
        Rectangle2D(Point2D(0.0, 0.0), Point2D(10.0, 5.0)),
        Rectangle2D(Point2D(-2.0, -3.0), Point2D(2.0, 3.0)),
        Rectangle2D(Point2D(0.0, 0.0), Point2D(7.0, 4.0)),
    ]

    assert rectangle_area_batch(rectangles) == pytest.approx(
        [50.0, 24.0, 28.0]
    )


def test_calculates_rectangle_perimeters_in_batch():
    rectangles = [
        Rectangle2D(Point2D(0.0, 0.0), Point2D(10.0, 5.0)),
        Rectangle2D(Point2D(-2.0, -3.0), Point2D(2.0, 3.0)),
        Rectangle2D(Point2D(0.0, 0.0), Point2D(7.0, 4.0)),
    ]

    assert rectangle_perimeter_batch(rectangles) == pytest.approx(
        [30.0, 20.0, 22.0]
    )


def test_all_batch_operations_accept_empty_inputs():
    assert distance_batch([], []) == []
    assert segment_length_batch([]) == []
    assert rectangle_area_batch([]) == []
    assert rectangle_perimeter_batch([]) == []


def test_distance_batch_rejects_invalid_later_element():
    with pytest.raises(ValueError, match="rejected the input"):
        distance_batch(
            [
                Point2D(0.0, 0.0),
                Point2D(math.nan, 1.0),
            ],
            [
                Point2D(3.0, 4.0),
                Point2D(2.0, 2.0),
            ],
        )


def test_segment_length_batch_rejects_invalid_later_element():
    segments = [
        LineSegment2D(Point2D(0.0, 0.0), Point2D(3.0, 4.0)),
        LineSegment2D(Point2D(2.0, 2.0), Point2D(2.0, 2.0)),
    ]

    with pytest.raises(ValueError, match="rejected the input"):
        segment_length_batch(segments)


def test_rectangle_area_batch_rejects_invalid_later_element():
    rectangles = [
        Rectangle2D(Point2D(0.0, 0.0), Point2D(10.0, 5.0)),
        Rectangle2D(Point2D(0.0, 0.0), Point2D(0.0, 5.0)),
    ]

    with pytest.raises(ValueError, match="rejected the input"):
        rectangle_area_batch(rectangles)


def test_rectangle_perimeter_batch_rejects_invalid_later_element():
    rectangles = [
        Rectangle2D(Point2D(0.0, 0.0), Point2D(10.0, 5.0)),
        Rectangle2D(Point2D(0.0, 0.0), Point2D(0.0, 5.0)),
    ]

    with pytest.raises(ValueError, match="rejected the input"):
        rectangle_perimeter_batch(rectangles)

def test_check_status_accepts_success():
    native_geometry._check_status(
        native_geometry.BS_GEOMETRY_OK,
        "test operation",
    )


def test_check_status_rejects_invalid_argument():
    with pytest.raises(ValueError, match="rejected the input"):
        native_geometry._check_status(
            native_geometry.BS_GEOMETRY_INVALID_ARGUMENT,
            "test operation",
        )


def test_check_status_rejects_internal_error():
    with pytest.raises(RuntimeError, match="internal error"):
        native_geometry._check_status(
            native_geometry.BS_GEOMETRY_INTERNAL_ERROR,
            "test operation",
        )


def test_check_status_rejects_unknown_status():
    with pytest.raises(RuntimeError, match="unknown status 99"):
        native_geometry._check_status(
            99,
            "test operation",
        )
