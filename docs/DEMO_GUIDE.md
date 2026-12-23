# BuildSight AI — Local Demo Guide

## 1. Purpose

This guide explains how to set up and inspect the BuildSight AI development environment on Windows.

The demo uses the repository's local Python environment and native geometry build. The default configuration uses mock LLM mode to avoid requiring paid model API calls for core development and validation.

## 2. Prerequisites

Install and configure:

- Windows 10 or Windows 11.
- Python 3.13.
- Git.
- MSYS2 UCRT64 with GCC and G++.
- Tesseract OCR, if demonstrating OCR functionality.

Verify Python and Git:

```powershell
python --version
git --version
```

Verify the native compiler:

```powershell
C:\msys64\ucrt64\bin\g++.exe --version
```

## 3. Clone the Repository

```powershell
git clone https://github.com/poojapandit1109-boop/buildsight-ai-platform.git

Set-Location buildsight-ai-platform
```

## 4. Create the Python Environment

```powershell
py -3.13 -m venv .venv

.\.venv\Scripts\Activate.ps1

python -m pip install --upgrade pip

python -m pip install -e ".[dev]"
```

If the repository has already been cloned and its virtual environment exists, activate that environment instead of recreating it.

## 5. Configure Environment Variables

Start from the supplied template:

```powershell
Copy-Item .env.example .env
```

The supplied development defaults include:

```dotenv
APP_NAME=BuildSight AI
APP_ENV=development
DEBUG=true
LLM_PROVIDER=mock
DATABASE_URL=sqlite:///./buildsight.db
```

Keep secrets out of Git. Do not commit real API keys or credentials.

## 6. Build Native Geometry

From the repository root:

```powershell
powershell -ExecutionPolicy Bypass -File .\cpp\build.ps1
```

The native geometry build produces the project DLL under:

`cpp\build\buildsight_geometry.dll`

Configure the native runtime directory if required by the local environment:

```powershell
$env:BUILDSIGHT_NATIVE_RUNTIME_DIR = "C:\msys64\ucrt64\bin"
```

## 7. Run Automated Tests

Run the full Python suite:

```powershell
python -m pytest -q
```

Run static analysis:

```powershell
python -m ruff check .
```

Verify Python compilation:

```powershell
python -m compileall -q src tests
```

The native build script also handles its configured native build and test checks.

## 8. Start the API

Start the FastAPI application using its application factory:

```powershell
python -m uvicorn buildsight.api.app:create_app --factory --host 127.0.0.1 --port 8000
```

Open the interactive API documentation:

http://127.0.0.1:8000/docs

The API documentation displays the routes registered by the running application.

## 9. Suggested Demo Walkthrough

A useful portfolio walkthrough is:

1. Introduce the pre-construction problem and the platform architecture.
2. Explain drawing ingestion and OCR-assisted inspection.
3. Demonstrate geometry validation and native C++ acceleration.
4. Explain 3D digital-twin snapshots, comparisons, and model history.
5. Walk through merge, recovery, compensation, and provenance concepts.
6. Explain quantity and material estimation with explicit rules.
7. Demonstrate evidence enforcement and auditability.
8. Show the automated test suite and GitHub Actions validation.

Only demonstrate endpoints and workflows that are actually available in the checked-out version.

## 10. Important Limitations

- OCR and extracted drawing information require validation.
- Estimation results depend on input quality and explicitly configured rules.
- Mock LLM mode does not demonstrate live LLM inference.
- Local development instructions do not establish a production deployment.
- The project is not certified for construction execution or professional quantity surveying.

## 11. Troubleshooting

### Native DLL not found

Verify the native build completed and that the configured runtime directory contains the required compiler runtime DLLs.

### Tesseract unavailable

Verify the Tesseract executable is installed and the configured executable path is valid.

### Python dependency errors

Activate the project virtual environment and run:

```powershell
python -m pip check
```

### API startup errors

Check the application configuration, environment variables, and terminal traceback before changing application code.
