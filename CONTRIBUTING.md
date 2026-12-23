# Contributing

Thank you for your interest in BuildSight AI.

## Development environment

- Windows 10/11.
- Python 3.13.
- Git.
- MSYS2 UCRT64 GCC/G++ for native geometry.
- Tesseract OCR for OCR-dependent workflows.

Create and install the development environment:

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
```

Build the native C++ engine:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\cpp\build.ps1
```

## Before submitting changes

Run the full Python suite:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

Run lint:

```powershell
.\.venv\Scripts\python.exe -m ruff check .
```

Run compilation checks:

```powershell
.\.venv\Scripts\python.exe -m compileall -q src tests
```

For changed Python files, run Ruff formatting checks:

```powershell
.\.venv\Scripts\python.exe -m ruff format --check path\to\changed_file.py
```

## Engineering expectations

- Prefer focused, reviewable changes.
- Add regression tests for bug fixes.
- Preserve deterministic behavior where applicable.
- Validate external input explicitly.
- Do not introduce implicit geometry, material, or cost assumptions.
- Preserve audit provenance and evidence integrity guarantees.
- Do not commit secrets, local databases, uploaded drawings, or generated build
  artifacts.
- Do not introduce paid external API requirements into core test execution.
- Document new configuration variables and operational prerequisites.

## Pull requests

Include:

- A concise description of the change.
- The motivation and relevant design decisions.
- Tests and validation commands executed.
- Any configuration or migration implications.
- Known limitations or follow-up work.

Changes affecting digital twin history, recovery, compensation, or evidence
verification should include focused regression tests.
