# BuildSight AI

**Agentic Pre-Construction, Digital Twin & Quantity Estimation Platform**

BuildSight AI is a portfolio engineering project that explores how autonomous
AI agents, computer vision, computational geometry, and spatial reasoning
can support construction pre-construction workflows.

## Planned capabilities

- Architectural drawing ingestion.
- Computer vision-based drawing intelligence.
- CAD drawing processing.
- Deterministic geometry calculations using C++.
- Python and C++ integration.
- Spatial reasoning and 3D digital twin generation.
- LangGraph-based multi-agent orchestration.
- Human-in-the-loop estimator review.
- Quantity takeoff and Bill of Quantities generation.
- Evaluation, observability, and production reliability.

## Technology

- Python 3.13
- FastAPI
- Pydantic
- LangGraph
- OpenCV
- PyTorch
- C++
- pybind11
- ezdxf
- IfcOpenShell
- Three.js
- Pytest
- Ruff

## Development principles

- Mock mode by default.
- No paid LLM API calls required for core development.
- Deterministic geometry calculations.
- Explicit human approval for uncertain estimates.
- Test-driven development.
- Reproducible and auditable outputs.

## Project status

Day 1: Repository and development environment setup.

## Native C++ Geometry Engine

BuildSight AI includes a native C++20 geometry engine integrated with Python through a C-compatible API and ctypes.

### Architecture

- C++ geometry core: `cpp/src/geometry.cpp`
- C API bridge: `cpp/src/geometry_c.cpp`
- C++ headers: `cpp/include/buildsight/`
- Python integration: `src/buildsight/native_geometry.py`
- Native tests: `cpp/tests/`
- Python tests: `tests/unit/test_native_geometry.py`

### Capabilities

- 2D point validation and Euclidean distance.
- Line segment validation and length.
- Rectangle validation, width, height, area, and perimeter.
- Safe C API error translation.
- Python exception mapping for native errors.

### Windows Build

Prerequisite: MSYS2 UCRT64 with GCC/G++ installed at `C:\msys64\ucrt64\bin`.

Run `powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\cpp\build.ps1` from the project root.

### Validation

- C++ core: 18 tests passed.
- C API DLL: 10 tests passed.
- Python integration: 11 tests passed.
- Full BuildSight suite: 356 tests passed.
- Ruff: all checks passed.

Native build artifacts are excluded from Git through `.gitignore`.

## Native Geometry Benchmark

BuildSight benchmarks pure Python geometry reference functions against the native C++ geometry engine through Python `ctypes` integration.

Operations include point distance, segment length, rectangle area, and rectangle perimeter.

The benchmark checks numerical equivalence, performs 1,000 warmup iterations, and uses `time.perf_counter_ns()` to measure repeated workloads. It reports median latency, throughput, minimum and maximum latency, the Python-to-native latency ratio, and environment metadata.

Run it with:

```powershell
.\.venv\Scripts\python.exe -m benchmarks.geometry_benchmark
```

Customize iterations and repeats with `--iterations 100000 --repeats 7`.

For small scalar operations, Python-to-C++ boundary and data-conversion overhead can exceed the computation time. This does not establish that C++ is generally slower; batch-oriented native operations may amortize this overhead.

The generated JSON report is stored locally at `reports/benchmarks/geometry-benchmark.json` and excluded from Git.

Run benchmark tests with `.\.venv\Scripts\python.exe -m pytest tests/unit/test_geometry_benchmark.py -q`.
