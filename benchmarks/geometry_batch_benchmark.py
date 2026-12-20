from __future__ import annotations

import argparse
import json
import math
import platform
import statistics
import sys
import time
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from pathlib import Path

from buildsight.native_geometry import (
    LineSegment2D,
    Point2D,
    Rectangle2D,
)
from buildsight.native_geometry import distance as native_distance
from buildsight.native_geometry import distance_batch as native_distance_batch
from buildsight.native_geometry import rectangle_area as native_rectangle_area
from buildsight.native_geometry import rectangle_area_batch as native_rectangle_area_batch
from buildsight.native_geometry import rectangle_perimeter as native_rectangle_perimeter
from buildsight.native_geometry import rectangle_perimeter_batch as native_rectangle_perimeter_batch
from buildsight.native_geometry import segment_length as native_segment_length
from buildsight.native_geometry import segment_length_batch as native_segment_length_batch

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = (
    PROJECT_ROOT / "reports" / "benchmarks" / "geometry-batch-benchmark.json"
)

DEFAULT_SIZES = (1, 10, 100, 1_000, 10_000)
DEFAULT_REPEATS = 7
DEFAULT_WARMUPS = 2


def _build_inputs(size: int) -> dict:
    if size < 1:
        raise ValueError("size must be at least 1")

    first_points = [
        Point2D(float(index), float(index + 1))
        for index in range(size)
    ]

    second_points = [
        Point2D(float(index + 3), float(index + 5))
        for index in range(size)
    ]

    segments = [
        LineSegment2D(
            start=Point2D(float(index), float(index)),
            end=Point2D(float(index + 3), float(index + 4)),
        )
        for index in range(size)
    ]

    rectangles = [
        Rectangle2D(
            minimum=Point2D(float(index), float(index)),
            maximum=Point2D(float(index + 5), float(index + 10)),
        )
        for index in range(size)
    ]

    return {
        "first_points": first_points,
        "second_points": second_points,
        "segments": segments,
        "rectangles": rectangles,
    }


def _build_cases(size: int) -> dict[
    str,
    tuple[Callable[[], list[float]], Callable[[], list[float]]],
]:
    inputs = _build_inputs(size)

    first_points = inputs["first_points"]
    second_points = inputs["second_points"]
    segments = inputs["segments"]
    rectangles = inputs["rectangles"]

    return {
        "point_distance": (
            lambda: [
                native_distance(first, second)
                for first, second in zip(first_points, second_points, strict=True)
            ],
            lambda: native_distance_batch(first_points, second_points),
        ),
        "segment_length": (
            lambda: [
                native_segment_length(segment)
                for segment in segments
            ],
            lambda: native_segment_length_batch(segments),
        ),
        "rectangle_area": (
            lambda: [
                native_rectangle_area(rectangle)
                for rectangle in rectangles
            ],
            lambda: native_rectangle_area_batch(rectangles),
        ),
        "rectangle_perimeter": (
            lambda: [
                native_rectangle_perimeter(rectangle)
                for rectangle in rectangles
            ],
            lambda: native_rectangle_perimeter_batch(rectangles),
        ),
    }


def _validate_equivalence(
    scalar_results: Sequence[float],
    batch_results: Sequence[float],
    operation: str,
) -> dict[str, float]:
    if len(scalar_results) != len(batch_results):
        raise AssertionError(
            f"{operation} result count mismatch: "
            f"scalar={len(scalar_results)}, batch={len(batch_results)}"
        )

    maximum_absolute_error = 0.0

    for index, (scalar_value, batch_value) in enumerate(
        zip(scalar_results, batch_results, strict=True)
    ):
        if not math.isclose(
            scalar_value,
            batch_value,
            rel_tol=1e-12,
            abs_tol=1e-12,
        ):
            raise AssertionError(
                f"{operation} mismatch at index {index}: "
                f"scalar={scalar_value}, batch={batch_value}"
            )

        maximum_absolute_error = max(
            maximum_absolute_error,
            abs(scalar_value - batch_value),
        )

    return {
        "items_validated": len(scalar_results),
        "maximum_absolute_error": maximum_absolute_error,
    }


def _measure(
    function: Callable[[], list[float]],
    size: int,
    repeats: int,
    warmups: int,
) -> dict[str, float]:
    for _ in range(warmups):
        function()

    samples = []

    for _ in range(repeats):
        start = time.perf_counter_ns()
        results = function()
        elapsed_ns = time.perf_counter_ns() - start

        if len(results) != size:
            raise RuntimeError(
                f"Expected {size} results, received {len(results)}."
            )

        samples.append(float(elapsed_ns))

    median_total_ns = statistics.median(samples)
    median_ns_per_item = median_total_ns / size

    return {
        "median_total_ns": median_total_ns,
        "median_total_us": median_total_ns / 1_000.0,
        "median_ns_per_item": median_ns_per_item,
        "items_per_second": (
            size * 1_000_000_000.0 / median_total_ns
            if median_total_ns > 0
            else 0.0
        ),
        "minimum_total_ns": min(samples),
        "maximum_total_ns": max(samples),
    }


def run_benchmark(
    sizes: Sequence[int] = DEFAULT_SIZES,
    repeats: int = DEFAULT_REPEATS,
    warmups: int = DEFAULT_WARMUPS,
) -> dict:
    if not sizes:
        raise ValueError("sizes must contain at least one value")

    if any(size < 1 for size in sizes):
        raise ValueError("every batch size must be at least 1")

    if repeats < 1:
        raise ValueError("repeats must be at least 1")

    if warmups < 0:
        raise ValueError("warmups cannot be negative")

    size_results = {}

    for size in sizes:
        cases = _build_cases(size)
        operation_results = {}

        for name, (scalar_function, batch_function) in cases.items():
            scalar_correctness = scalar_function()
            batch_correctness = batch_function()

            correctness = _validate_equivalence(
                scalar_correctness,
                batch_correctness,
                name,
            )

            scalar_metrics = _measure(
                scalar_function,
                size,
                repeats,
                warmups,
            )

            batch_metrics = _measure(
                batch_function,
                size,
                repeats,
                warmups,
            )

            scalar_total = scalar_metrics["median_total_ns"]
            batch_total = batch_metrics["median_total_ns"]

            speedup = (
                scalar_total / batch_total
                if batch_total > 0
                else 0.0
            )

            operation_results[name] = {
                "correctness": correctness,
                "scalar_ctypes": scalar_metrics,
                "batch_ctypes": batch_metrics,
                "batch_speedup": speedup,
            }

        size_results[str(size)] = {
            "batch_size": size,
            "operations": operation_results,
        }

    return {
        "benchmark": "BuildSight Native Geometry Batch Benchmark",
        "timestamp_utc": datetime.now(UTC).isoformat(),
        "environment": {
            "python_version": sys.version,
            "platform": platform.platform(),
            "processor": platform.processor(),
            "architecture": platform.machine(),
        },
        "configuration": {
            "batch_sizes": list(sizes),
            "repeats": repeats,
            "warmup_runs": warmups,
            "timing_method": "time.perf_counter_ns",
            "aggregation": "median",
            "comparison": (
                "Repeated scalar ctypes calls versus one batch ctypes call"
            ),
        },
        "sizes": size_results,
    }


def save_report(report: dict, output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)

    output_path.write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Benchmark scalar and batch native geometry operations."
    )

    parser.add_argument(
        "--sizes",
        type=int,
        nargs="+",
        default=list(DEFAULT_SIZES),
        help="Batch sizes to benchmark.",
    )

    parser.add_argument(
        "--repeats",
        type=int,
        default=DEFAULT_REPEATS,
        help="Number of timing repeats per operation.",
    )

    parser.add_argument(
        "--warmups",
        type=int,
        default=DEFAULT_WARMUPS,
        help="Number of untimed warmup runs per operation.",
    )

    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT,
        help="JSON report output path.",
    )

    args = parser.parse_args()

    report = run_benchmark(
        sizes=args.sizes,
        repeats=args.repeats,
        warmups=args.warmups,
    )

    save_report(report, args.output)

    print("\n=== BUILDSIGHT BATCH GEOMETRY BENCHMARK ===")
    print(
        f"Batch sizes: {args.sizes} | "
        f"Repeats: {args.repeats} | "
        f"Warmups: {args.warmups}"
    )

    print("\n=== PERFORMANCE RESULTS ===")

    for size, size_result in report["sizes"].items():
        print(f"\nBatch size: {size}")

        for name, result in size_result["operations"].items():
            scalar_ns = result["scalar_ctypes"]["median_total_ns"]
            batch_ns = result["batch_ctypes"]["median_total_ns"]
            speedup = result["batch_speedup"]

            print(f"  {name}")
            print(f"    Scalar total: {scalar_ns:,.0f} ns")
            print(f"    Batch total:  {batch_ns:,.0f} ns")
            print(f"    Batch speedup: {speedup:.3f}x")

    print(f"\nJSON report: {args.output}")
    print("\nBatch benchmark completed successfully.")


if __name__ == "__main__":
    main()