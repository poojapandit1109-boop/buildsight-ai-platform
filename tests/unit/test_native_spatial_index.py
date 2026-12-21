import random
from pathlib import Path

import pytest

from buildsight.native_geometry import (
    Point2D,
    Rectangle2D,
    UniformGridSpatialIndex,
)

_DLL_PATH = Path(__file__).resolve().parents[2] / "cpp" / "build" / "buildsight_geometry.dll"

pytestmark = pytest.mark.skipif(
    not _DLL_PATH.is_file(),
    reason="BuildSight native geometry DLL has not been built.",
)


def rectangle(min_x, min_y, max_x, max_y):
    return Rectangle2D(
        Point2D(min_x, min_y),
        Point2D(max_x, max_y),
    )


def intersects(first, second):
    return (
        first.minimum.x <= second.maximum.x
        and first.maximum.x >= second.minimum.x
        and first.minimum.y <= second.maximum.y
        and first.maximum.y >= second.minimum.y
    )


def test_creates_empty_spatial_index():
    with UniformGridSpatialIndex(rectangle(0, 0, 100, 100), 10, 10) as index:
        assert index.size == 0


def test_rejects_zero_grid_rows():
    with pytest.raises(ValueError):
        UniformGridSpatialIndex(rectangle(0, 0, 100, 100), 0, 10)


def test_rejects_zero_grid_columns():
    with pytest.raises(ValueError):
        UniformGridSpatialIndex(rectangle(0, 0, 100, 100), 10, 0)


@pytest.mark.parametrize(
    "rows, columns",
    [(True, 10), (10, False), (2.5, 10)],
)
def test_rejects_non_integer_grid_dimensions(rows, columns):
    with pytest.raises(TypeError):
        UniformGridSpatialIndex(
            rectangle(0, 0, 100, 100),
            rows,
            columns,
        )


def test_inserts_rectangles_and_tracks_size():
    with UniformGridSpatialIndex(rectangle(0, 0, 100, 100), 10, 10) as index:
        index.insert(rectangle(1, 1, 8, 8))
        index.insert(rectangle(20, 20, 30, 30))
        assert index.size == 2


def test_returns_sorted_unique_candidate_indices():
    with UniformGridSpatialIndex(rectangle(0, 0, 100, 100), 10, 10) as index:
        index.insert(rectangle(1, 1, 35, 35))
        index.insert(rectangle(40, 40, 50, 50))

        results = index.query_candidates(rectangle(5, 5, 45, 45))

        assert results == [0, 1]
        assert results == sorted(set(results))


def test_exact_query_returns_intersecting_rectangles():
    with UniformGridSpatialIndex(rectangle(0, 0, 100, 100), 10, 10) as index:
        index.insert(rectangle(1, 1, 8, 8))
        index.insert(rectangle(10, 10, 20, 20))
        index.insert(rectangle(70, 70, 80, 80))

        assert index.query_intersections(rectangle(5, 5, 15, 15)) == [0, 1]


def test_empty_query_results_are_supported():
    with UniformGridSpatialIndex(rectangle(0, 0, 100, 100), 10, 10) as index:
        assert index.query_candidates(rectangle(1, 1, 5, 5)) == []
        assert index.query_intersections(rectangle(1, 1, 5, 5)) == []


def test_detects_rectangles_touching_at_boundary():
    with UniformGridSpatialIndex(rectangle(0, 0, 100, 100), 10, 10) as index:
        index.insert(rectangle(10, 10, 20, 20))
        assert index.query_intersections(rectangle(20, 15, 25, 18)) == [0]


def test_rejects_rectangle_outside_grid_bounds():
    with UniformGridSpatialIndex(rectangle(0, 0, 100, 100), 10, 10) as index:
        with pytest.raises(ValueError):
            index.insert(rectangle(95, 95, 105, 105))


def test_rejects_invalid_inserted_rectangle():
    with UniformGridSpatialIndex(rectangle(0, 0, 100, 100), 10, 10) as index:
        with pytest.raises(ValueError):
            index.insert(rectangle(10, 10, 10, 20))

        assert index.size == 0


def test_rejects_query_outside_grid_bounds():
    with UniformGridSpatialIndex(rectangle(0, 0, 100, 100), 10, 10) as index:
        with pytest.raises(ValueError):
            index.query_candidates(rectangle(-1, 0, 5, 5))


def test_clear_removes_all_inserted_rectangles():
    with UniformGridSpatialIndex(rectangle(0, 0, 100, 100), 10, 10) as index:
        index.insert(rectangle(1, 1, 10, 10))
        index.insert(rectangle(20, 20, 30, 30))
        index.clear()

        assert index.size == 0
        assert index.query_candidates(rectangle(0, 0, 100, 100)) == []


def test_supports_insertion_after_clear():
    with UniformGridSpatialIndex(rectangle(0, 0, 100, 100), 10, 10) as index:
        index.insert(rectangle(1, 1, 10, 10))
        index.clear()
        index.insert(rectangle(20, 20, 30, 30))

        assert index.size == 1
        assert index.query_intersections(rectangle(15, 15, 35, 35)) == [0]


def test_close_is_idempotent_and_operations_after_close_fail():
    index = UniformGridSpatialIndex(rectangle(0, 0, 100, 100), 10, 10)

    index.close()
    index.close()

    with pytest.raises(RuntimeError, match="closed"):
        _ = index.size


def test_context_manager_closes_index():
    index = UniformGridSpatialIndex(rectangle(0, 0, 100, 100), 10, 10)

    with index as managed_index:
        assert managed_index.size == 0

    with pytest.raises(RuntimeError, match="closed"):
        managed_index.query_candidates(rectangle(0, 0, 10, 10))


def test_randomized_queries_match_brute_force_intersections():
    generator = random.Random(20261221)
    inserted = []

    with UniformGridSpatialIndex(rectangle(0, 0, 100, 100), 10, 10) as index:
        for _ in range(200):
            x1 = generator.uniform(0, 90)
            y1 = generator.uniform(0, 90)
            x2 = min(100, x1 + generator.uniform(0.1, 10))
            y2 = min(100, y1 + generator.uniform(0.1, 10))

            item = rectangle(x1, y1, x2, y2)
            inserted.append(item)
            index.insert(item)

        assert index.size == len(inserted)

        for _ in range(200):
            x1 = generator.uniform(0, 90)
            y1 = generator.uniform(0, 90)

            query = rectangle(
                x1,
                y1,
                min(100, x1 + generator.uniform(0.1, 15)),
                min(100, y1 + generator.uniform(0.1, 15)),
            )

            expected = [
                position for position, item in enumerate(inserted) if intersects(item, query)
            ]

            actual = index.query_intersections(query)
            candidates = index.query_candidates(query)

            assert actual == expected
            assert candidates == sorted(set(candidates))
            assert set(expected).issubset(candidates)
