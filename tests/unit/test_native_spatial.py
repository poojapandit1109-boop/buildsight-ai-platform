import math
from pathlib import Path

import pytest

from buildsight.native_geometry import (
    Point2D,
    Rectangle2D,
    collection_bounds,
    point_in_rectangle,
    point_in_rectangle_batch,
    rectangles_intersect,
)

DLL_PATH = (
    Path(__file__).resolve().parents[2]
    / "cpp"
    / "build"
    / "buildsight_geometry.dll"
)

pytestmark = pytest.mark.skipif(
    not DLL_PATH.is_file(),
    reason="Native geometry DLL has not been built.",
)


def rect(x1, y1, x2, y2):
    return Rectangle2D(
        Point2D(x1, y1),
        Point2D(x2, y2),
    )


def test_collection_bounds_single():
    rectangle = rect(1, 2, 5, 8)
    assert collection_bounds([rectangle]) == rectangle


def test_collection_bounds_multiple():
    rectangles = [
        rect(0, 0, 2, 3),
        rect(-4, 1, 1, 8),
        rect(3, -5, 9, 2),
    ]
    assert collection_bounds(rectangles) == rect(-4, -5, 9, 8)


def test_collection_bounds_empty():
    with pytest.raises(ValueError):
        collection_bounds([])


def test_collection_bounds_invalid():
    with pytest.raises(ValueError):
        collection_bounds([
            rect(0, 0, 2, 2),
            rect(1, 1, 1, 3),
        ])


@pytest.mark.parametrize(
    "point, expected",
    [
        (Point2D(1, 1), True),
        (Point2D(0, 0), True),
        (Point2D(2, 2), True),
        (Point2D(0, 1), True),
        (Point2D(2, 1), True),
        (Point2D(-0.1, 1), False),
        (Point2D(2.1, 1), False),
        (Point2D(1, 3), False),
    ],
)
def test_point_in_rectangle(point, expected):
    assert point_in_rectangle(point, rect(0, 0, 2, 2)) is expected


def test_point_in_rectangle_invalid_point():
    with pytest.raises(ValueError):
        point_in_rectangle(
            Point2D(math.nan, 1),
            rect(0, 0, 2, 2),
        )


def test_point_in_rectangle_invalid_rectangle():
    with pytest.raises(ValueError):
        point_in_rectangle(
            Point2D(1, 1),
            rect(2, 0, 1, 2),
        )


@pytest.mark.parametrize(
    "other, expected",
    [
        (rect(1, 1, 3, 3), True),
        (rect(0.5, 0.5, 1.5, 1.5), True),
        (rect(2, 0, 4, 2), True),
        (rect(2, 2, 4, 4), True),
        (rect(3, 3, 4, 4), False),
        (rect(-3, 0, -1, 2), False),
    ],
)
def test_rectangles_intersect(other, expected):
    first = rect(0, 0, 2, 2)
    assert rectangles_intersect(first, other) is expected
    assert rectangles_intersect(other, first) is expected


def test_rectangles_intersect_invalid():
    with pytest.raises(ValueError):
        rectangles_intersect(
            rect(0, 0, 2, 2),
            rect(1, 1, 1, 3),
        )


def test_point_in_rectangle_batch():
    points = [
        Point2D(1, 1),
        Point2D(0, 0),
        Point2D(2, 2),
        Point2D(3, 3),
        Point2D(-1, 1),
    ]

    rectangle = rect(0, 0, 2, 2)

    assert point_in_rectangle_batch(points, rectangle) == [
        True, True, True, False, False
    ]


def test_point_in_rectangle_batch_empty():
    assert point_in_rectangle_batch([], rect(0, 0, 2, 2)) == []


def test_point_in_rectangle_batch_matches_scalar():
    rectangle = rect(-2, -2, 2, 2)
    points = [
        Point2D(x, y)
        for x in range(-4, 5)
        for y in range(-4, 5)
    ]

    expected = [
        point_in_rectangle(point, rectangle)
        for point in points
    ]

    assert point_in_rectangle_batch(points, rectangle) == expected


def test_point_in_rectangle_batch_invalid_point():
    points = [
        Point2D(1, 1),
        Point2D(math.inf, 0),
    ]

    with pytest.raises(ValueError):
        point_in_rectangle_batch(points, rect(0, 0, 2, 2))


def test_point_in_rectangle_batch_invalid_rectangle():
    with pytest.raises(ValueError):
        point_in_rectangle_batch(
            [Point2D(1, 1)],
            rect(0, 0, 0, 2),
        )
