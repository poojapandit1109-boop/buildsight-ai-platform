import json

import pytest
from benchmarks import geometry_spatial_benchmark as benchmark

DLL_PATH = (
    benchmark.PROJECT_ROOT
    / "cpp"
    / "build"
    / "buildsight_geometry.dll"
)

pytestmark = pytest.mark.skipif(
    not DLL_PATH.exists(),
    reason="Native geometry DLL has not been built.",
)


def test_build_inputs_creates_requested_number_of_items():
    inputs = benchmark._build_inputs(5)

    assert len(inputs["points"]) == 5
    assert len(inputs["rectangles"]) == 5
    assert len(inputs["query_rectangles"]) == 5
    assert isinstance(inputs["query_rectangle"], benchmark.Rectangle2D)


@pytest.mark.parametrize("size", [0, -1, -10])
def test_build_inputs_rejects_invalid_size(size):
    with pytest.raises(ValueError, match="size must be at least 1"):
        benchmark._build_inputs(size)


def test_validate_equivalence_accepts_matching_results():
    result = benchmark._validate_equivalence(
        [True, False, True],
        [True, False, True],
        "test_operation",
    )

    assert result == {"items_validated": 3}


def test_validate_equivalence_rejects_result_count_mismatch():
    with pytest.raises(AssertionError, match="result count mismatch"):
        benchmark._validate_equivalence(
            [True, False],
            [True],
            "test_operation",
        )


def test_validate_equivalence_rejects_value_mismatch():
    with pytest.raises(AssertionError, match="mismatch at index 1"):
        benchmark._validate_equivalence(
            [True, False],
            [True, True],
            "test_operation",
        )


def test_run_benchmark_returns_expected_structure():
    report = benchmark.run_benchmark(
        sizes=[1, 5],
        repeats=1,
        warmups=0,
    )

    assert report["benchmark"] == (
        "BuildSight Native Geometry Spatial Benchmark"
    )

    assert report["configuration"]["batch_sizes"] == [1, 5]
    assert report["configuration"]["repeats"] == 1
    assert report["configuration"]["warmup_runs"] == 0

    assert set(report["sizes"]) == {"1", "5"}

    for size in ("1", "5"):
        result = report["sizes"][size]

        assert result["batch_size"] == int(size)

        operations = result["operations"]

        assert set(operations) == {
            "point_in_rectangle",
            "collection_bounds",
            "rectangles_intersect",
        }

        containment = operations["point_in_rectangle"]

        assert containment["correctness"]["items_validated"] == int(size)
        assert containment["scalar_ctypes"]["median_total_ns"] > 0
        assert containment["batch_ctypes"]["median_total_ns"] > 0
        assert containment["batch_speedup"] > 0

        bounds = operations["collection_bounds"]

        assert bounds["correctness"]["valid"] is True
        assert bounds["correctness"]["input_rectangles"] == int(size)
        assert (
            bounds["correctness"]["expected_bounds"]
            == bounds["correctness"]["actual_bounds"]
        )
        assert bounds["metrics"]["median_total_ns"] > 0

        intersections = operations["rectangles_intersect"]

        assert intersections["correctness"]["items_validated"] == int(size)
        assert intersections["correctness"]["matches_reference"] is True
        assert (
            intersections["correctness"]["true_results"]
            + intersections["correctness"]["false_results"]
            == int(size)
        )
        assert intersections["metrics"]["median_total_ns"] > 0


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"sizes": []}, "sizes must contain"),
        ({"sizes": [1, 0]}, "every batch size"),
        ({"sizes": [-1]}, "every batch size"),
        ({"repeats": 0}, "repeats must be at least 1"),
        ({"warmups": -1}, "warmups cannot be negative"),
    ],
)
def test_run_benchmark_rejects_invalid_configuration(kwargs, message):
    with pytest.raises(ValueError, match=message):
        benchmark.run_benchmark(**kwargs)


def test_save_report_writes_valid_json(tmp_path):
    report = {
        "benchmark": "test-spatial-benchmark",
        "sizes": {"1": {"batch_size": 1}},
    }

    output_path = tmp_path / "reports" / "spatial-report.json"

    benchmark.save_report(report, output_path)

    assert output_path.exists()

    saved_report = json.loads(
        output_path.read_text(encoding="utf-8")
    )

    assert saved_report == report