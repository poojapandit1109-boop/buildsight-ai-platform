# BuildSight AI

**Agentic Pre-Construction, Digital Twin & Quantity Estimation Platform**

BuildSight AI is an engineering portfolio project exploring how computer
vision, deterministic computational geometry, spatial reasoning, digital
twins, and agent-assisted workflows can support construction pre-construction
processes.

The project combines Python application services with a native C++ geometry
engine. Its emphasis is on deterministic calculations, explicit validation,
traceable state transitions, evidence integrity, and human review where
automated decisions require oversight.

## Project capabilities

### Drawing intelligence and ingestion

- Architectural drawing ingestion and document processing.
- Drawing inspection, OCR, text extraction, dimensions, scale, and geometry
  workflows.
- Input validation and structured processing results.
- API routes for drawing and inspection workflows.

### Geometry and spatial computation

- Python geometry and measurement modules.
- Native C++20 geometry engine exposed through a C-compatible API and Python
  `ctypes` integration.
- Scalar and batch geometry operations.
- Rectangle intersection, point containment, collection bounds, and spatial
  indexing.
- Deterministic validation and explicit error handling.

### 3D digital twin

- Structured 3D building elements and geometry validation.
- Spatial validation for bounds, overlap, and boundary contact.
- Snapshot history, navigation, and version comparison.
- Deterministic merge, recovery planning, recovery execution, and compensation
  workflows.
- Provenance records for auditable state transitions.

### Estimation and review

- Quantity, material, and cost estimation pipeline components.
- Explicit quantity status handling.
- Configurable material consumption rules.
- Human review workflows for uncertain or restricted decisions.
- No silent inference of missing material properties or cost assumptions.

### Evidence and governance

- Digital twin audit-chain support.
- Evidence package export and import.
- Evidence integrity verification.
- Evidence enforcement decisions, including allow, human review, and block.
- Evidence analytics and dashboard API support.

### API

The FastAPI application currently registers routes for:

- Health checks.
- Tasks.
- Drawings.
- Inspection.
- Digital twin evidence enforcement.

Application construction is provided through `buildsight.api.app.create_app`.

## Documentation

- [Architecture](docs/ARCHITECTURE.md)
- [Local Demo Guide](docs/DEMO_GUIDE.md)
- [Contributing](CONTRIBUTING.md)
- [Security](SECURITY.md)
- [Changelog](CHANGELOG.md)

## Architecture

```text
BuildSight AI
|
+-- API
|   +-- FastAPI application
|   +-- Health, task, drawing, inspection, evidence routes
|
+-- Ingestion and Vision
|   +-- Document and drawing processing
|   +-- OCR and image analysis
|
+-- Geometry
|   +-- Python geometry
|   +-- Native C++20 geometry
|   +-- Spatial indexing
|
+-- Digital Twin
|   +-- 3D models and snapshots
|   +-- History and comparison
|   +-- Merge and recovery
|   +-- Compensation and provenance
|   +-- Evidence and integrity
|
+-- Estimation and Review
|   +-- Quantity and material calculations
|   +-- Cost estimation
|   +-- Human review
|
+-- Reporting and Database
```

## Technology

| Area | Technology |
|---|---|
| Language | Python 3.13 |
| API | FastAPI |
| Data validation | Pydantic |
| Configuration | pydantic-settings |
| Image processing | OpenCV, Pillow |
| Document processing | pypdf, pypdfium2 |
| OCR integration | Tesseract / pytesseract |
| Native computation | C++20 |
| Python-native integration | ctypes |
| Testing | pytest |
| Linting | Ruff |
| Persistence configuration | SQLite by default |

## Repository structure

```text
.
├── benchmarks/
├── cpp/
│   ├── include/
│   ├── src/
│   ├── tests/
│   └── build.ps1
├── data/
├── docs/
├── examples/
├── reports/
├── scripts/
├── src/
│   └── buildsight/
│       ├── agents/
│       ├── api/
│       ├── core/
│       ├── database/
│       ├── digital_twin/
│       ├── estimation/
│       ├── geometry/
│       ├── ingestion/
│       ├── reporting/
│       ├── review/
│       └── vision/
└── tests/
```

## Windows development setup

### Requirements

- Windows 10 or Windows 11.
- Python 3.13.
- Git.
- MSYS2 UCRT64 with GCC/G++ for native geometry.
- Tesseract OCR for OCR-dependent workflows.

### 1. Clone and create the environment

```powershell
git clone https://github.com/poojapandit1109-boop/buildsight-ai-platform.git
cd buildsight-ai-platform

py -3.13 -m venv .venv

.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
```

### 2. Configure the environment

Copy the example configuration:

```powershell
Copy-Item .env.example .env
```

The default development configuration uses:

```dotenv
APP_NAME=BuildSight AI
APP_ENV=development
DEBUG=true
LLM_PROVIDER=mock
DATABASE_URL=sqlite:///./buildsight.db
```

Mock mode avoids requiring paid LLM API calls for core development.

Do not commit `.env`, API keys, uploaded drawings, or confidential project
data.

### 3. Build the native C++ engine

Install MSYS2 UCRT64 GCC/G++ and ensure the compiler is available at:

```text
C:\msys64\ucrt64\bin
```

Build the native library and run its native test executables:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\cpp\build.ps1
```

The build generates local artifacts under `cpp\build`, including
`buildsight_geometry.dll`.

### 4. Run the Python test suite

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

### 5. Run static checks

```powershell
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m compileall -q src tests
```

### 6. Start the API

```powershell
.\.venv\Scripts\python.exe -m uvicorn buildsight.api.app:create_app --factory --reload
```

Open the interactive API documentation at:

```text
http://127.0.0.1:8000/docs
```

## Native geometry benchmarks

The repository includes geometry, batch geometry, spatial geometry, and
spatial-index benchmark modules under `benchmarks/`.

For example:

```powershell
.\.venv\Scripts\python.exe -m benchmarks.geometry_benchmark
```

```powershell
.\.venv\Scripts\python.exe -m benchmarks.geometry_batch_benchmark
```

```powershell
.\.venv\Scripts\python.exe -m benchmarks.geometry_spatial_benchmark
```

Benchmark measurements depend on hardware, compiler, workload, and runtime
conditions. They should not be interpreted as universal performance guarantees.

## Engineering principles

- Deterministic geometry and spatial calculations.
- Explicit input validation and bounded data models.
- Reproducible, testable state transitions.
- Auditable provenance for digital twin operations.
- Evidence integrity verification.
- Human review for uncertain or restricted decisions.
- Mock LLM mode for core development.
- No implicit invention of missing estimation assumptions.
- Regression testing for critical workflows.

## Project status

BuildSight has progressed beyond its initial repository setup into an
integrated engineering portfolio project covering drawing workflows,
geometry, estimation, digital twin state management, recovery and
compensation, evidence governance, and API integration.

The repository includes automated Python tests and native C++ tests. The
latest recorded baseline on December 23, 2026, was 1,630 passing Python tests.
A GitHub Actions workflow is configured to build the native geometry engine and run lint, compilation, and Python test checks on pushes and pull requests.

This is a portfolio engineering project. The presence of automated tests and
validation workflows does not, by itself, constitute certification for
production deployment or construction engineering use.

## Security

See [SECURITY.md](SECURITY.md) for vulnerability reporting guidance.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for local validation and contribution
expectations.
