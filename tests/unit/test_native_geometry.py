import math
from pathlib import Path

import pytest

from buildsight import native_geometry
from buildsight.native_geometry import (
    LineSegment2D,
    Point2D,
    Rectangle2D,
    distance,
    rectangle_area,
    rectangle_perimeter,
    segment_length,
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
