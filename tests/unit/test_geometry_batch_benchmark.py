import json
import math

import pytest
from benchmarks import geometry_batch_benchmark as benchmark


def test_build_inputs_creates_requested_number_of_items():
    inputs = benchmark._build_inputs(5)

    assert len(inputs["first_points"]) == 5
    assert len(inputs["second_points"]) == 5
    assert len(inputs["segments"]) == 5
    assert len(inputs["rectangles"]) == 5


@pytest.mark.parametrize("size", [0, -1])
def test_build_inputs_rejects_invalid_size(size):
    with pytest.raises(ValueError, match="size"):
        benchmark._build_inputs(size)


def test_validate_equivalence_accepts_matching_results():
    result = benchmark._validate_equivalence(
        [5.0, 10.0, 15.0],
        [5.0, 10.0, 15.0],
        "distance",
    )

    assert result["items_validated"] == 3
    assert result["maximum_absolute_error"] == 0.0


def test_validate_equivalence_accepts_small_floating_point_error():
    result = benchmark._validate_equivalence(
        [5.0],
        [5.0 + 1e-13],
        "distance",
    )

    assert result["items_validated"] == 1
    assert result["maximum_absolute_error"] > 0.0


def test_validate_equivalence_rejects_different_result_counts():
    with pytest.raises(AssertionError, match="result count mismatch"):
        benchmark._validate_equivalence(
            [5.0, 10.0],
            [5.0],
            "distance",
        )


def test_validate_equivalence_rejects_different_values():
    with pytest.raises(AssertionError, match="distance mismatch at index 1"):
        benchmark._validate_equivalence(
            [5.0, 10.0],
            [5.0, 11.0],
            "distance",
        )


def test_measure_returns_consistent_metrics(monkeypatch):
    clock_values = iter([0, 1_000, 2_000, 4_000])

    monkeypatch.setattr(
        benchmark.time,
        "perf_counter_ns",
        lambda: next(clock_values),
    )

    result = benchmark._measure(
        function=lambda: [1.0, 2.0],
        size=2,
        repeats=2,
        warmups=0,
    )

    assert result["median_total_ns"] == pytest.approx(1_500.0)
    assert result["median_total_us"] == pytest.approx(1.5)
    assert result["median_ns_per_item"] == pytest.approx(750.0)
    assert result["items_per_second"] == pytest.approx(
        2 * 1_000_000_000.0 / 1_500.0
    )
    assert result["minimum_total_ns"] == pytest.approx(1_000.0)
    assert result["maximum_total_ns"] == pytest.approx(2_000.0)


def test_measure_rejects_wrong_result_count():
    with pytest.raises(RuntimeError, match="Expected 2 results"):
        benchmark._measure(
            function=lambda: [1.0],
            size=2,
            repeats=1,
            warmups=0,
        )


@pytest.mark.parametrize(
    ("sizes", "repeats", "warmups"),
    [
        ([], 1, 0),
        ([0], 1, 0),
        ([-1], 1, 0),
        ([1], 0, 0),
        ([1], -1, 0),
        ([1], 1, -1),
    ],
)
def test_run_benchmark_rejects_invalid_configuration(
    sizes,
    repeats,
    warmups,
):
    with pytest.raises(ValueError):
        benchmark.run_benchmark(
            sizes=sizes,
            repeats=repeats,
            warmups=warmups,
        )


def test_save_report_creates_valid_json(tmp_path):
    report = {
        "benchmark": "BuildSight Native Geometry Batch Benchmark",
        "sizes": {
            "10": {
                "batch_size": 10,
            }
        },
    }

    output_path = tmp_path / "nested" / "batch-benchmark.json"

    benchmark.save_report(report, output_path)

    assert output_path.is_file()
    assert json.loads(output_path.read_text(encoding="utf-8")) == report


def test_run_benchmark_produces_all_operations_when_dll_exists():
    from pathlib import Path

    dll_path = (
        Path(__file__).resolve().parents[2]
        / "cpp"
        / "build"
        / "buildsight_geometry.dll"
    )

    if not dll_path.is_file():
        pytest.skip("BuildSight native geometry DLL has not been built.")

    report = benchmark.run_benchmark(
        sizes=[1, 5],
        repeats=1,
        warmups=0,
    )

    assert report["configuration"]["batch_sizes"] == [1, 5]
    assert set(report["sizes"]) == {"1", "5"}

    expected_operations = {
        "point_distance",
        "segment_length",
        "rectangle_area",
        "rectangle_perimeter",
    }

    for size_result in report["sizes"].values():
        assert set(size_result["operations"]) == expected_operations

        for operation in size_result["operations"].values():
            assert operation["correctness"]["items_validated"] > 0
            assert operation["scalar_ctypes"]["median_total_ns"] > 0
            assert operation["batch_ctypes"]["median_total_ns"] > 0
            assert operation["batch_speedup"] > 0

            assert math.isfinite(operation["batch_speedup"])