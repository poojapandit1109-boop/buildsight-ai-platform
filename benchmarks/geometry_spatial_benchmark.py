from __future__ import annotations

import argparse
import json
import platform
import statistics
import sys
import time
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from pathlib import Path

from buildsight.native_geometry import (
    Point2D,
    Rectangle2D,
    collection_bounds,
    point_in_rectangle,
    point_in_rectangle_batch,
    rectangles_intersect,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = (
    PROJECT_ROOT / "reports" / "benchmarks" / "geometry-spatial-benchmark.json"
)

DEFAULT_SIZES = (1, 10, 100, 1_000, 10_000)
DEFAULT_REPEATS = 7
DEFAULT_WARMUPS = 2


def _rectangle(
    minimum_x: float,
    minimum_y: float,
    maximum_x: float,
    maximum_y: float,
) -> Rectangle2D:
    return Rectangle2D(
        Point2D(minimum_x, minimum_y),
        Point2D(maximum_x, maximum_y),
    )


def _build_inputs(size: int) -> dict:
    if size < 1:
        raise ValueError("size must be at least 1")

    points = [
        Point2D(float(index % 20), float(index % 15))
        for index in range(size)
    ]

    rectangles = [
        _rectangle(
            float(index),
            float(index),
            float(index + 10),
            float(index + 10),
        )
        for index in range(size)
    ]

    query_rectangles = [
        _rectangle(
            float(index + 5),
            float(index + 5),
            float(index + 15),
            float(index + 15),
        )
        for index in range(size)
    ]

    query_rectangle = _rectangle(0.0, 0.0, 10.0, 10.0)

    return {
        "points": points,
        "rectangles": rectangles,
        "query_rectangles": query_rectangles,
        "query_rectangle": query_rectangle,
    }


def _measure(
    function: Callable[[], list],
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

    return {
        "median_total_ns": median_total_ns,
        "median_total_us": median_total_ns / 1_000.0,
        "median_ns_per_item": median_total_ns / size,
        "items_per_second": (
            size * 1_000_000_000.0 / median_total_ns
            if median_total_ns > 0
            else 0.0
        ),
        "minimum_total_ns": min(samples),
        "maximum_total_ns": max(samples),
    }


def _validate_equivalence(
    expected: Sequence,
    actual: Sequence,
    operation: str,
) -> dict:
    if len(expected) != len(actual):
        raise AssertionError(
            f"{operation} result count mismatch: "
            f"expected={len(expected)}, actual={len(actual)}"
        )

    for index, (expected_value, actual_value) in enumerate(
        zip(expected, actual, strict=True)
    ):
        if expected_value != actual_value:
            raise AssertionError(
                f"{operation} mismatch at index {index}: "
                f"expected={expected_value}, actual={actual_value}"
            )

    return {"items_validated": len(expected)}


def _validate_collection_bounds(
    rectangles: Sequence[Rectangle2D],
    result: Rectangle2D,
) -> dict:
    expected = {
        "minimum_x": min(rectangle.minimum.x for rectangle in rectangles),
        "minimum_y": min(rectangle.minimum.y for rectangle in rectangles),
        "maximum_x": max(rectangle.maximum.x for rectangle in rectangles),
        "maximum_y": max(rectangle.maximum.y for rectangle in rectangles),
    }

    actual = {
        "minimum_x": result.minimum.x,
        "minimum_y": result.minimum.y,
        "maximum_x": result.maximum.x,
        "maximum_y": result.maximum.y,
    }

    if actual != expected:
        raise AssertionError(
            f"Collection bounds mismatch: expected={expected}, actual={actual}"
        )

    return {
        "valid": True,
        "input_rectangles": len(rectangles),
        "expected_bounds": expected,
        "actual_bounds": actual,
    }


def _expected_intersections(
    rectangles: Sequence[Rectangle2D],
    query_rectangles: Sequence[Rectangle2D],
) -> list[bool]:
    return [
        not (
            first.maximum.x < second.minimum.x
            or second.maximum.x < first.minimum.x
            or first.maximum.y < second.minimum.y
            or second.maximum.y < first.minimum.y
        )
        for first, second in zip(
            rectangles,
            query_rectangles,
            strict=True,
        )
    ]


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
        inputs = _build_inputs(size)

        points = inputs["points"]
        rectangles = inputs["rectangles"]
        query_rectangles = inputs["query_rectangles"]
        query_rectangle = inputs["query_rectangle"]

        def scalar_containment(
            points=points,
            query_rectangle=query_rectangle,
        ):
            return [
                point_in_rectangle(point, query_rectangle)
                for point in points
            ]

        def batch_containment(
            points=points,
            query_rectangle=query_rectangle,
        ):
            return point_in_rectangle_batch(
                points,
                query_rectangle,
            )

        def scalar_bounds(rectangles=rectangles):
            return [collection_bounds(rectangles)]

        def scalar_intersections(
            rectangles=rectangles,
            query_rectangles=query_rectangles,
        ):
            return [
                rectangles_intersect(first, second)
                for first, second in zip(
                    rectangles,
                    query_rectangles,
                    strict=True,
                )
            ]

        operations = {}

        scalar_results = scalar_containment()
        batch_results = batch_containment()

        correctness = _validate_equivalence(
            scalar_results,
            batch_results,
            "point_in_rectangle",
        )

        scalar_metrics = _measure(
            scalar_containment,
            size,
            repeats,
            warmups,
        )

        batch_metrics = _measure(
            batch_containment,
            size,
            repeats,
            warmups,
        )

        operations["point_in_rectangle"] = {
            "correctness": correctness,
            "scalar_ctypes": scalar_metrics,
            "batch_ctypes": batch_metrics,
            "batch_speedup": (
                scalar_metrics["median_total_ns"]
                / batch_metrics["median_total_ns"]
            ),
        }

        bounds_result = collection_bounds(rectangles)

        operations["collection_bounds"] = {
            "correctness": _validate_collection_bounds(
                rectangles,
                bounds_result,
            ),
            "metrics": _measure(
                scalar_bounds,
                1,
                repeats,
                warmups,
            ),
        }

        intersection_results = scalar_intersections()

        expected_intersections = _expected_intersections(
            rectangles,
            query_rectangles,
        )

        intersection_validation = _validate_equivalence(
            expected_intersections,
            intersection_results,
            "rectangles_intersect",
        )

        operations["rectangles_intersect"] = {
            "correctness": {
                **intersection_validation,
                "matches_reference": True,
                "true_results": sum(intersection_results),
                "false_results": len(intersection_results)
                - sum(intersection_results),
            },
            "metrics": _measure(
                scalar_intersections,
                size,
                repeats,
                warmups,
            ),
        }

        size_results[str(size)] = {
            "batch_size": size,
            "operations": operations,
        }

    return {
        "benchmark": "BuildSight Native Geometry Spatial Benchmark",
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
        description="Benchmark native spatial geometry operations."
    )

    parser.add_argument(
        "--sizes",
        type=int,
        nargs="+",
        default=list(DEFAULT_SIZES),
    )

    parser.add_argument(
        "--repeats",
        type=int,
        default=DEFAULT_REPEATS,
    )

    parser.add_argument(
        "--warmups",
        type=int,
        default=DEFAULT_WARMUPS,
    )

    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT,
    )

    args = parser.parse_args()

    report = run_benchmark(
        sizes=args.sizes,
        repeats=args.repeats,
        warmups=args.warmups,
    )

    save_report(report, args.output)

    print("\n=== BUILDSIGHT SPATIAL GEOMETRY BENCHMARK ===")
    print(
        f"Batch sizes: {args.sizes} | "
        f"Repeats: {args.repeats} | "
        f"Warmups: {args.warmups}"
    )

    for size, result in report["sizes"].items():
        print(f"\nBatch size: {size}")

        for name, operation in result["operations"].items():
            print(f"  {name}")

            if "batch_speedup" in operation:
                print(
                    "    Scalar: "
                    f"{operation['scalar_ctypes']['median_total_us']:.3f} us"
                )
                print(
                    "    Batch:  "
                    f"{operation['batch_ctypes']['median_total_us']:.3f} us"
                )
                print(
                    f"    Speedup: {operation['batch_speedup']:.3f}x"
                )
            else:
                print(
                    "    Median: "
                    f"{operation['metrics']['median_total_us']:.3f} us"
                )

    print(f"\nJSON report: {args.output}")
    print("\nSpatial benchmark completed successfully.")


if __name__ == "__main__":
    main()