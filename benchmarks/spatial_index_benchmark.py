from __future__ import annotations

import argparse
import json
import math
import platform
import random
import statistics
import sys
import time
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from pathlib import Path

from buildsight.native_geometry import (
    Point2D,
    Rectangle2D,
    UniformGridSpatialIndex,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = PROJECT_ROOT / "reports" / "benchmarks" / "spatial-index-benchmark.json"

DEFAULT_SIZES = (100, 1_000, 5_000)
DEFAULT_QUERY_COUNT = 200
DEFAULT_ROWS = 100
DEFAULT_COLUMNS = 100
DEFAULT_REPEATS = 5
DEFAULT_WARMUPS = 1
DEFAULT_SEED = 20261221

MIN_COORDINATE = 0.0
MAX_COORDINATE = 10_000.0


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


def _intersects(first: Rectangle2D, second: Rectangle2D) -> bool:
    return not (
        first.maximum.x < second.minimum.x
        or second.maximum.x < first.minimum.x
        or first.maximum.y < second.minimum.y
        or second.maximum.y < first.minimum.y
    )


def _build_dataset(
    size: int,
    query_count: int,
    seed: int,
) -> tuple[list[Rectangle2D], list[Rectangle2D], Rectangle2D]:
    if size < 1:
        raise ValueError("size must be at least 1")

    if query_count < 1:
        raise ValueError("query_count must be at least 1")

    generator = random.Random(seed)

    bounds = _rectangle(
        MIN_COORDINATE,
        MIN_COORDINATE,
        MAX_COORDINATE,
        MAX_COORDINATE,
    )

    rectangles = []

    for _ in range(size):
        width = generator.uniform(5.0, 100.0)
        height = generator.uniform(5.0, 100.0)

        minimum_x = generator.uniform(
            MIN_COORDINATE,
            MAX_COORDINATE - width,
        )
        minimum_y = generator.uniform(
            MIN_COORDINATE,
            MAX_COORDINATE - height,
        )

        rectangles.append(
            _rectangle(
                minimum_x,
                minimum_y,
                minimum_x + width,
                minimum_y + height,
            )
        )

    queries = []

    for _ in range(query_count):
        width = generator.uniform(20.0, 250.0)
        height = generator.uniform(20.0, 250.0)

        minimum_x = generator.uniform(
            MIN_COORDINATE,
            MAX_COORDINATE - width,
        )
        minimum_y = generator.uniform(
            MIN_COORDINATE,
            MAX_COORDINATE - height,
        )

        queries.append(
            _rectangle(
                minimum_x,
                minimum_y,
                minimum_x + width,
                minimum_y + height,
            )
        )

    return rectangles, queries, bounds


def _brute_force_query(
    rectangles: Sequence[Rectangle2D],
    query: Rectangle2D,
) -> list[int]:
    return [index for index, rectangle in enumerate(rectangles) if _intersects(rectangle, query)]


def _brute_force_all(
    rectangles: Sequence[Rectangle2D],
    queries: Sequence[Rectangle2D],
) -> list[list[int]]:
    return [_brute_force_query(rectangles, query) for query in queries]


def _native_all(
    index: UniformGridSpatialIndex,
    queries: Sequence[Rectangle2D],
) -> list[list[int]]:
    return [index.query_intersections(query) for query in queries]


def _validate_results(
    expected: Sequence[Sequence[int]],
    actual: Sequence[Sequence[int]],
) -> dict:
    if len(expected) != len(actual):
        raise AssertionError(
            f"Query result count mismatch: expected={len(expected)}, actual={len(actual)}"
        )

    total_expected_hits = 0

    for query_number, (expected_indices, actual_indices) in enumerate(
        zip(expected, actual, strict=True)
    ):
        if list(expected_indices) != list(actual_indices):
            raise AssertionError(
                f"Spatial query mismatch at query {query_number}: "
                f"expected={list(expected_indices)}, "
                f"actual={list(actual_indices)}"
            )

        total_expected_hits += len(expected_indices)

    return {
        "valid": True,
        "queries_validated": len(expected),
        "exact_intersections": total_expected_hits,
    }


def _percentile_95(samples: Sequence[float]) -> float:
    ordered = sorted(samples)
    index = max(0, math.ceil(0.95 * len(ordered)) - 1)
    return ordered[index]


def _measure(
    function: Callable[[], list],
    expected_count: int,
    repeats: int,
    warmups: int,
) -> dict:
    for _ in range(warmups):
        results = function()

        if len(results) != expected_count:
            raise RuntimeError(f"Expected {expected_count} query results, received {len(results)}.")

    samples = []

    for _ in range(repeats):
        start = time.perf_counter_ns()
        results = function()
        elapsed_ns = time.perf_counter_ns() - start

        if len(results) != expected_count:
            raise RuntimeError(f"Expected {expected_count} query results, received {len(results)}.")

        samples.append(float(elapsed_ns))

    median_total_ns = statistics.median(samples)
    p95_total_ns = _percentile_95(samples)

    return {
        "median_total_ns": median_total_ns,
        "median_total_us": median_total_ns / 1_000.0,
        "median_per_query_us": (median_total_ns / expected_count / 1_000.0),
        "p95_total_ns": p95_total_ns,
        "p95_total_us": p95_total_ns / 1_000.0,
        "minimum_total_ns": min(samples),
        "maximum_total_ns": max(samples),
        "repeats": repeats,
    }


def _validate_configuration(
    sizes: Sequence[int],
    query_count: int,
    rows: int,
    columns: int,
    repeats: int,
    warmups: int,
) -> None:
    if not sizes:
        raise ValueError("sizes must contain at least one value")

    if any(isinstance(size, bool) or not isinstance(size, int) or size < 1 for size in sizes):
        raise ValueError("every size must be a positive integer")

    if query_count < 1:
        raise ValueError("query_count must be at least 1")

    if rows < 1 or columns < 1:
        raise ValueError("rows and columns must be positive")

    if rows * columns > 1_000_000:
        raise ValueError("grid cannot exceed 1,000,000 cells")

    if repeats < 1:
        raise ValueError("repeats must be at least 1")

    if warmups < 0:
        raise ValueError("warmups cannot be negative")


def run_benchmark(
    sizes: Sequence[int] = DEFAULT_SIZES,
    query_count: int = DEFAULT_QUERY_COUNT,
    rows: int = DEFAULT_ROWS,
    columns: int = DEFAULT_COLUMNS,
    repeats: int = DEFAULT_REPEATS,
    warmups: int = DEFAULT_WARMUPS,
    seed: int = DEFAULT_SEED,
) -> dict:
    _validate_configuration(
        sizes,
        query_count,
        rows,
        columns,
        repeats,
        warmups,
    )

    size_results = {}

    for size in sizes:
        rectangles, queries, bounds = _build_dataset(
            size,
            query_count,
            seed,
        )

        brute_results = _brute_force_all(rectangles, queries)

        build_start = time.perf_counter_ns()

        with UniformGridSpatialIndex(bounds, rows, columns) as index:
            for rectangle in rectangles:
                index.insert(rectangle)

            build_elapsed_ns = time.perf_counter_ns() - build_start

            if index.size != size:
                raise RuntimeError(f"Index size mismatch: expected={size}, actual={index.size}")

            candidate_results = [index.query_candidates(query) for query in queries]

            native_results = _native_all(index, queries)

            correctness = _validate_results(
                brute_results,
                native_results,
            )

            candidate_count = sum(len(result) for result in candidate_results)
            exact_hit_count = sum(len(result) for result in brute_results)

            if candidate_count < exact_hit_count:
                raise AssertionError("Candidate count cannot be smaller than exact hits.")

            total_possible_checks = size * query_count

            candidate_reduction = (1.0 - candidate_count / total_possible_checks) * 100.0

            brute_metrics = _measure(
                lambda rectangles=rectangles, queries=queries: _brute_force_all(
                    rectangles, queries
                ),
                query_count,
                repeats,
                warmups,
            )

            native_metrics = _measure(
                lambda index=index, queries=queries: _native_all(index, queries),
                query_count,
                repeats,
                warmups,
            )

            speedup = (
                brute_metrics["median_total_ns"] / native_metrics["median_total_ns"]
                if native_metrics["median_total_ns"] > 0
                else 0.0
            )

            size_results[str(size)] = {
                "rectangle_count": size,
                "query_count": query_count,
                "grid": {
                    "rows": rows,
                    "columns": columns,
                    "cells": rows * columns,
                },
                "index_build": {
                    "total_ns": build_elapsed_ns,
                    "total_ms": build_elapsed_ns / 1_000_000.0,
                    "rectangles_inserted": size,
                },
                "correctness": correctness,
                "candidate_statistics": {
                    "total_possible_checks": total_possible_checks,
                    "candidate_count": candidate_count,
                    "exact_intersection_count": exact_hit_count,
                    "average_candidates_per_query": (candidate_count / query_count),
                    "average_exact_hits_per_query": (exact_hit_count / query_count),
                    "candidate_reduction_percent": candidate_reduction,
                },
                "query_performance": {
                    "brute_force": brute_metrics,
                    "native_uniform_grid": native_metrics,
                    "native_speedup": speedup,
                },
            }

    return {
        "benchmark": "BuildSight Uniform Grid Spatial Index Benchmark",
        "timestamp_utc": datetime.now(UTC).isoformat(),
        "environment": {
            "python_version": sys.version,
            "platform": platform.platform(),
            "processor": platform.processor(),
            "architecture": platform.machine(),
        },
        "configuration": {
            "sizes": list(sizes),
            "query_count": query_count,
            "grid_rows": rows,
            "grid_columns": columns,
            "repeats": repeats,
            "warmup_runs": warmups,
            "random_seed": seed,
            "timing_method": "time.perf_counter_ns",
            "aggregation": "median and nearest-rank p95",
            "comparison": (
                "Python brute-force rectangle checks versus native "
                "C++ uniform-grid exact intersection queries through ctypes"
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
    parser = argparse.ArgumentParser(description="Benchmark the native uniform-grid spatial index.")

    parser.add_argument(
        "--sizes",
        type=int,
        nargs="+",
        default=list(DEFAULT_SIZES),
    )
    parser.add_argument(
        "--queries",
        type=int,
        default=DEFAULT_QUERY_COUNT,
    )
    parser.add_argument(
        "--rows",
        type=int,
        default=DEFAULT_ROWS,
    )
    parser.add_argument(
        "--columns",
        type=int,
        default=DEFAULT_COLUMNS,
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
        "--seed",
        type=int,
        default=DEFAULT_SEED,
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT,
    )

    args = parser.parse_args()

    report = run_benchmark(
        sizes=args.sizes,
        query_count=args.queries,
        rows=args.rows,
        columns=args.columns,
        repeats=args.repeats,
        warmups=args.warmups,
        seed=args.seed,
    )

    save_report(report, args.output)

    print("\n=== BUILDSIGHT UNIFORM GRID SPATIAL INDEX BENCHMARK ===")
    print(f"Sizes: {args.sizes} | Queries: {args.queries} | Grid: {args.rows}x{args.columns}")
    print(f"Repeats: {args.repeats} | Warmups: {args.warmups} | Seed: {args.seed}")

    for size, result in report["sizes"].items():
        candidate = result["candidate_statistics"]
        performance = result["query_performance"]

        print(f"\nRectangles: {size}")
        print(f"  Index build: {result['index_build']['total_ms']:.3f} ms")
        print(f"  Correctness: {result['correctness']['queries_validated']} queries passed")
        print(f"  Average candidates/query: {candidate['average_candidates_per_query']:.2f}")
        print(f"  Average exact hits/query: {candidate['average_exact_hits_per_query']:.2f}")
        print(f"  Candidate reduction: {candidate['candidate_reduction_percent']:.2f}%")
        print(f"  Brute-force median: {performance['brute_force']['median_total_us']:.2f} us")
        print(
            f"  Native grid median: {performance['native_uniform_grid']['median_total_us']:.2f} us"
        )
        print(f"  Native grid p95: {performance['native_uniform_grid']['p95_total_us']:.2f} us")
        print(f"  Native speedup: {performance['native_speedup']:.3f}x")

    print(f"\nJSON report: {args.output}")
    print("\nSpatial index benchmark completed successfully.")


if __name__ == "__main__":
    main()
