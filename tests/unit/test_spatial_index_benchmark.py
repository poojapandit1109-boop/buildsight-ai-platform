import json

import pytest
from benchmarks import spatial_index_benchmark as benchmark

DLL_PATH = benchmark.PROJECT_ROOT / "cpp" / "build" / "buildsight_geometry.dll"

pytestmark = pytest.mark.skipif(
    not DLL_PATH.exists(),
    reason="Native geometry DLL has not been built.",
)


def test_build_dataset_creates_requested_rectangles_and_queries():
    rectangles, queries, bounds = benchmark._build_dataset(
        size=10,
        query_count=5,
        seed=123,
    )

    assert len(rectangles) == 10
    assert len(queries) == 5
    assert isinstance(bounds, benchmark.Rectangle2D)


def test_build_dataset_is_deterministic():
    first = benchmark._build_dataset(20, 10, 12345)
    second = benchmark._build_dataset(20, 10, 12345)

    first_rectangles, first_queries, _ = first
    second_rectangles, second_queries, _ = second

    assert first_rectangles == second_rectangles
    assert first_queries == second_queries


@pytest.mark.parametrize(
    ("size", "query_count", "message"),
    [
        (0, 5, "size must be at least 1"),
        (-1, 5, "size must be at least 1"),
        (5, 0, "query_count must be at least 1"),
        (5, -1, "query_count must be at least 1"),
    ],
)
def test_build_dataset_rejects_invalid_dimensions(
    size,
    query_count,
    message,
):
    with pytest.raises(ValueError, match=message):
        benchmark._build_dataset(size, query_count, 123)


def test_intersection_reference_detects_overlapping_rectangles():
    first = benchmark._rectangle(0.0, 0.0, 10.0, 10.0)
    overlapping = benchmark._rectangle(5.0, 5.0, 15.0, 15.0)
    separate = benchmark._rectangle(20.0, 20.0, 30.0, 30.0)

    assert benchmark._intersects(first, overlapping)
    assert not benchmark._intersects(first, separate)


def test_brute_force_query_returns_matching_insertion_indices():
    rectangles = [
        benchmark._rectangle(0.0, 0.0, 10.0, 10.0),
        benchmark._rectangle(20.0, 20.0, 30.0, 30.0),
        benchmark._rectangle(5.0, 5.0, 15.0, 15.0),
    ]

    query = benchmark._rectangle(8.0, 8.0, 12.0, 12.0)

    assert benchmark._brute_force_query(rectangles, query) == [0, 2]


def test_validate_results_accepts_matching_results():
    result = benchmark._validate_results(
        [[0, 2], [], [1]],
        [[0, 2], [], [1]],
    )

    assert result == {
        "valid": True,
        "queries_validated": 3,
        "exact_intersections": 3,
    }


def test_validate_results_rejects_query_count_mismatch():
    with pytest.raises(AssertionError, match="Query result count mismatch"):
        benchmark._validate_results(
            [[0], [1]],
            [[0]],
        )


def test_validate_results_rejects_intersection_mismatch():
    with pytest.raises(AssertionError, match="query 1"):
        benchmark._validate_results(
            [[0], [1]],
            [[0], []],
        )


@pytest.mark.parametrize(
    ("samples", "expected"),
    [
        ([10.0], 10.0),
        ([10.0, 20.0], 20.0),
        ([10.0, 20.0, 30.0, 40.0], 40.0),
        ([40.0, 10.0, 30.0, 20.0, 50.0], 50.0),
    ],
)
def test_percentile_95_uses_nearest_rank(samples, expected):
    assert benchmark._percentile_95(samples) == expected


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"sizes": []}, "sizes must contain"),
        ({"sizes": [0]}, "every size"),
        ({"sizes": [-1]}, "every size"),
        ({"sizes": [True]}, "every size"),
        ({"query_count": 0}, "query_count"),
        ({"rows": 0}, "rows and columns"),
        ({"columns": 0}, "rows and columns"),
        (
            {"rows": 1001, "columns": 1000},
            "1,000,000 cells",
        ),
        ({"repeats": 0}, "repeats"),
        ({"warmups": -1}, "warmups"),
    ],
)
def test_run_benchmark_rejects_invalid_configuration(kwargs, message):
    with pytest.raises(ValueError, match=message):
        benchmark.run_benchmark(**kwargs)


def test_run_benchmark_returns_correctness_and_performance_metrics():
    report = benchmark.run_benchmark(
        sizes=[20],
        query_count=5,
        rows=10,
        columns=10,
        repeats=1,
        warmups=0,
        seed=123,
    )

    assert report["benchmark"] == ("BuildSight Uniform Grid Spatial Index Benchmark")

    assert report["configuration"]["sizes"] == [20]
    assert report["configuration"]["query_count"] == 5
    assert report["configuration"]["random_seed"] == 123

    result = report["sizes"]["20"]

    assert result["rectangle_count"] == 20
    assert result["query_count"] == 5
    assert result["grid"]["rows"] == 10
    assert result["grid"]["columns"] == 10

    assert result["index_build"]["total_ns"] > 0
    assert result["index_build"]["rectangles_inserted"] == 20

    correctness = result["correctness"]

    assert correctness["valid"] is True
    assert correctness["queries_validated"] == 5

    candidate = result["candidate_statistics"]

    assert candidate["total_possible_checks"] == 100
    assert candidate["candidate_count"] >= candidate["exact_intersection_count"]
    assert 0.0 <= candidate["candidate_reduction_percent"] <= 100.0

    performance = result["query_performance"]

    for implementation in ("brute_force", "native_uniform_grid"):
        metrics = performance[implementation]

        assert metrics["median_total_ns"] > 0
        assert metrics["median_per_query_us"] > 0
        assert metrics["p95_total_ns"] > 0
        assert metrics["repeats"] == 1

    assert performance["native_speedup"] > 0


def test_save_report_writes_valid_json(tmp_path):
    report = {
        "benchmark": "test-spatial-index-benchmark",
        "sizes": {"10": {"rectangle_count": 10}},
    }

    output_path = tmp_path / "reports" / "spatial-index-report.json"

    benchmark.save_report(report, output_path)

    assert output_path.exists()

    saved_report = json.loads(output_path.read_text(encoding="utf-8"))

    assert saved_report == report
