import json
import math
from pathlib import Path

import pytest
from benchmarks import geometry_benchmark as benchmark

from buildsight.native_geometry import (
    LineSegment2D,
    Point2D,
    Rectangle2D,
)


def test_python_distance_calculates_euclidean_distance():
    result = benchmark.python_distance(
        Point2D(0.0, 0.0),
        Point2D(3.0, 4.0),
    )

    assert result == pytest.approx(5.0)


def test_python_segment_length_calculates_length():
    segment = LineSegment2D(
        start=Point2D(0.0, 0.0),
        end=Point2D(3.0, 4.0),
    )

    assert benchmark.python_segment_length(segment) == pytest.approx(5.0)


def test_python_rectangle_area_calculates_area():
    rectangle = Rectangle2D(
        minimum=Point2D(0.0, 0.0),
        maximum=Point2D(10.0, 5.0),
    )

    assert benchmark.python_rectangle_area(rectangle) == pytest.approx(50.0)


def test_python_rectangle_perimeter_calculates_perimeter():
    rectangle = Rectangle2D(
        minimum=Point2D(0.0, 0.0),
        maximum=Point2D(10.0, 5.0),
    )

    assert benchmark.python_rectangle_perimeter(rectangle) == pytest.approx(30.0)


def test_validate_equivalence_accepts_matching_results():
    cases = {
        "distance": (
            lambda: 5.0,
            lambda: 5.0,
        )
    }

    result = benchmark._validate_equivalence(cases)

    assert result["distance"]["python_result"] == 5.0
    assert result["distance"]["native_result"] == 5.0


def test_validate_equivalence_rejects_mismatched_results():
    cases = {
        "distance": (
            lambda: 5.0,
            lambda: 6.0,
        )
    }

    with pytest.raises(AssertionError, match="distance mismatch"):
        benchmark._validate_equivalence(cases)


def test_measure_returns_consistent_metrics(monkeypatch):
    monkeypatch.setattr(benchmark, "WARMUP_ITERATIONS", 0)

    clock_values = iter([0, 1_000, 2_000, 4_000])

    monkeypatch.setattr(
        benchmark.time,
        "perf_counter_ns",
        lambda: next(clock_values),
    )

    result = benchmark._measure(
        function=lambda: 1.0,
        iterations=10,
        repeats=2,
    )

    assert result["median_ns_per_operation"] == pytest.approx(150.0)
    assert result["median_us_per_operation"] == pytest.approx(0.15)
    assert result["operations_per_second"] == pytest.approx(
        1_000_000_000.0 / 150.0
    )
    assert result["minimum_ns_per_operation"] == pytest.approx(100.0)
    assert result["maximum_ns_per_operation"] == pytest.approx(200.0)


@pytest.mark.parametrize(
    ("iterations", "repeats"),
    [
        (0, 1),
        (1, 0),
        (-1, 1),
        (1, -1),
    ],
)
def test_run_benchmark_rejects_invalid_configuration(iterations, repeats):
    with pytest.raises(ValueError):
        benchmark.run_benchmark(
            iterations=iterations,
            repeats=repeats,
        )


def test_save_report_creates_valid_json(tmp_path):
    report = {
        "benchmark": "BuildSight Native Geometry",
        "operations": {
            "point_distance": {
                "native_speedup": 0.5,
            }
        },
    }

    output_path = tmp_path / "nested" / "benchmark.json"

    benchmark.save_report(report, output_path)

    assert output_path.is_file()
    assert json.loads(output_path.read_text(encoding="utf-8")) == report


def test_run_benchmark_produces_all_geometry_operations():
    dll_path = (
        Path(__file__).resolve().parents[2]
        / "cpp"
        / "build"
        / "buildsight_geometry.dll"
    )

    if not dll_path.is_file():
        pytest.skip("BuildSight native geometry DLL has not been built.")

    report = benchmark.run_benchmark(
        iterations=10,
        repeats=1,
    )

    assert set(report["operations"]) == {
        "point_distance",
        "segment_length",
        "rectangle_area",
        "rectangle_perimeter",
    }

    assert report["configuration"]["iterations_per_repeat"] == 10
    assert report["configuration"]["repeats"] == 1

    for result in report["operations"].values():
        assert math.isclose(
            result["correctness"]["python_result"],
            result["correctness"]["native_result"],
            rel_tol=1e-12,
            abs_tol=1e-12,
        )

        assert result["python"]["median_ns_per_operation"] > 0
        assert result["native_ctypes"]["median_ns_per_operation"] > 0
