from __future__ import annotations

import argparse
import json
import math
import platform
import statistics
import sys
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

from buildsight.native_geometry import (
    LineSegment2D,
    Point2D,
    Rectangle2D,
)
from buildsight.native_geometry import distance as native_distance
from buildsight.native_geometry import rectangle_area as native_rectangle_area
from buildsight.native_geometry import rectangle_perimeter as native_rectangle_perimeter
from buildsight.native_geometry import segment_length as native_segment_length

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = PROJECT_ROOT / "reports" / "benchmarks" / "geometry-benchmark.json"

WARMUP_ITERATIONS = 1_000
DEFAULT_ITERATIONS = 100_000
DEFAULT_REPEATS = 7


def python_distance(first: Point2D, second: Point2D) -> float:
    return math.hypot(
        second.x - first.x,
        second.y - first.y,
    )


def python_segment_length(segment: LineSegment2D) -> float:
    return python_distance(segment.start, segment.end)


def python_rectangle_area(rectangle: Rectangle2D) -> float:
    width = rectangle.maximum.x - rectangle.minimum.x
    height = rectangle.maximum.y - rectangle.minimum.y
    return width * height


def python_rectangle_perimeter(rectangle: Rectangle2D) -> float:
    width = rectangle.maximum.x - rectangle.minimum.x
    height = rectangle.maximum.y - rectangle.minimum.y
    return 2.0 * (width + height)


def _build_cases() -> dict[str, tuple[Callable[[], float], Callable[[], float]]]:
    first = Point2D(10.0, 20.0)
    second = Point2D(40.0, 60.0)

    segment = LineSegment2D(
        start=Point2D(5.0, 8.0),
        end=Point2D(35.0, 48.0),
    )

    rectangle = Rectangle2D(
        minimum=Point2D(10.0, 20.0),
        maximum=Point2D(110.0, 70.0),
    )

    return {
        "point_distance": (
            lambda: python_distance(first, second),
            lambda: native_distance(first, second),
        ),
        "segment_length": (
            lambda: python_segment_length(segment),
            lambda: native_segment_length(segment),
        ),
        "rectangle_area": (
            lambda: python_rectangle_area(rectangle),
            lambda: native_rectangle_area(rectangle),
        ),
        "rectangle_perimeter": (
            lambda: python_rectangle_perimeter(rectangle),
            lambda: native_rectangle_perimeter(rectangle),
        ),
    }


def _validate_equivalence(
    cases: dict[str, tuple[Callable[[], float], Callable[[], float]]],
) -> dict[str, dict[str, float]]:
    results = {}

    for name, (python_function, native_function) in cases.items():
        python_result = python_function()
        native_result = native_function()

        if not math.isclose(
            python_result,
            native_result,
            rel_tol=1e-12,
            abs_tol=1e-12,
        ):
            raise AssertionError(
                f"{name} mismatch: Python={python_result}, "
                f"native={native_result}"
            )

        results[name] = {
            "python_result": python_result,
            "native_result": native_result,
        }

    return results


def _measure(
    function: Callable[[], float],
    iterations: int,
    repeats: int,
) -> dict[str, float]:
    samples = []

    for _ in range(WARMUP_ITERATIONS):
        function()

    for _ in range(repeats):
        start = time.perf_counter_ns()

        for _ in range(iterations):
            function()

        elapsed_ns = time.perf_counter_ns() - start
        samples.append(elapsed_ns / iterations)

    median_ns = statistics.median(samples)

    return {
        "median_ns_per_operation": median_ns,
        "median_us_per_operation": median_ns / 1_000.0,
        "operations_per_second": 1_000_000_000.0 / median_ns,
        "minimum_ns_per_operation": min(samples),
        "maximum_ns_per_operation": max(samples),
    }


def run_benchmark(
    iterations: int = DEFAULT_ITERATIONS,
    repeats: int = DEFAULT_REPEATS,
) -> dict:
    if iterations < 1:
        raise ValueError("iterations must be at least 1")

    if repeats < 1:
        raise ValueError("repeats must be at least 1")

    cases = _build_cases()

    correctness = _validate_equivalence(cases)

    operation_results = {}

    for name, (python_function, native_function) in cases.items():
        python_metrics = _measure(
            python_function,
            iterations,
            repeats,
        )

        native_metrics = _measure(
            native_function,
            iterations,
            repeats,
        )

        speedup = (
            python_metrics["median_ns_per_operation"]
            / native_metrics["median_ns_per_operation"]
        )

        operation_results[name] = {
            "correctness": correctness[name],
            "python": python_metrics,
            "native_ctypes": native_metrics,
            "native_speedup": speedup,
        }

    return {
        "benchmark": "BuildSight Native Geometry",
        "timestamp_utc": datetime.now(UTC).isoformat(),
        "environment": {
            "python_version": sys.version,
            "platform": platform.platform(),
            "processor": platform.processor(),
            "architecture": platform.machine(),
        },
        "configuration": {
            "iterations_per_repeat": iterations,
            "repeats": repeats,
            "warmup_iterations": WARMUP_ITERATIONS,
            "timing_method": "time.perf_counter_ns",
            "aggregation": "median",
        },
        "operations": operation_results,
    }


def save_report(report: dict, output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)

    output_path.write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Benchmark BuildSight Python and native C++ geometry."
    )

    parser.add_argument(
        "--iterations",
        type=int,
        default=DEFAULT_ITERATIONS,
        help="Operations per repeat.",
    )

    parser.add_argument(
        "--repeats",
        type=int,
        default=DEFAULT_REPEATS,
        help="Number of timing repeats.",
    )

    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT,
        help="JSON report output path.",
    )

    args = parser.parse_args()

    report = run_benchmark(
        iterations=args.iterations,
        repeats=args.repeats,
    )

    save_report(report, args.output)

    print("\n=== BUILDSIGHT GEOMETRY BENCHMARK ===")

    print(
        f"Iterations: {args.iterations:,} | "
        f"Repeats: {args.repeats}"
    )

    print("\n=== PERFORMANCE RESULTS ===")

    for name, result in report["operations"].items():
        python_ns = result["python"]["median_ns_per_operation"]
        native_ns = result["native_ctypes"]["median_ns_per_operation"]
        speedup = result["native_speedup"]

        print(f"\n{name}")
        print(f"  Python:       {python_ns:,.2f} ns/op")
        print(f"  Native ctypes:{native_ns:,.2f} ns/op")
        print(f"  Speedup:      {speedup:.3f}x")

    print(f"\nJSON report: {args.output}")
    print("\nBenchmark completed successfully.")


if __name__ == "__main__":
    main()
