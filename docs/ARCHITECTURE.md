# BuildSight AI — Architecture

## 1. Overview

BuildSight AI is an engineering portfolio platform for pre-construction workflows. It combines drawing ingestion, computer-vision-assisted document inspection, computational geometry, 3D digital-twin management, quantity estimation, review, and evidence governance.

The architecture separates API orchestration from domain computation. Geometry and estimation use explicit, deterministic rules wherever possible. Uncertain or incomplete results are surfaced for review rather than silently treated as verified facts.

## 2. High-Level Architecture

```text
                  Client / API Consumer
                          |
                          v
                    FastAPI Layer
                          |
             +------------+------------+
             |            |            |
             v            v            v
          Ingestion     Digital      Tasks and
          and Vision     Twin        Evidence APIs
             |            |            |
             v            v            |
       Drawing Data       Geometry     |
             |            |            |
             +------->  Estimation    |
                          |            |
                          v            v
                      Review and Governance
                              |
                              v
                       Reporting / Analytics
                              |
                              v
                         Data Storage
```

This diagram represents the logical responsibilities and interactions. It is not a deployment topology.

## 3. Main Components

### API

The FastAPI application exposes application capabilities through HTTP endpoints. It provides the entry point for health checks, tasks, drawings, inspection, and digital-twin evidence-enforcement workflows.

Application creation is available through:

`buildsight.api.app:create_app`

The API also exposes interactive documentation through Swagger UI when the application is running.

### Ingestion and Vision

The ingestion layer handles drawing and document inputs. Its responsibilities include document processing, image handling, OCR integration, text extraction, and preparation of drawing information for downstream inspection and geometry operations.

Supported tooling includes Pillow, OpenCV, pypdf, pypdfium2, and Tesseract through pytesseract.

Extracted information should be treated as input requiring validation, not as automatically verified construction data.

### Geometry

The geometry layer provides computational operations used to interpret and validate spatial information.

Python provides the primary application-facing geometry functionality. A native C++20 implementation provides accelerated geometry operations through a C API and Python ctypes integration.

The native engine includes operations for bounds, rectangle intersection, point containment, batch processing, and spatial indexing.

### 3D Digital Twin

The digital-twin layer represents building elements and their relationships across model snapshots.

Its capabilities include:

- 3D building-element representation.
- Spatial validation and boundary-contact reporting.
- Snapshot history and navigation.
- Model comparison and change classification.
- Deterministic merge and recovery workflows.
- Recovery compensation and provenance.
- Evidence export, import, and integrity verification.

Changes and recovery operations are represented through explicit records so that model transitions can be inspected and audited.

### Estimation and Review

The estimation layer supports quantity, material, and cost estimation workflows.

It uses explicit material-consumption rules and exposes quantity status information. Missing or invalid information is not silently replaced with assumed material properties, waste factors, or costs.

Review workflows provide a way to handle uncertain results and require human judgment where automated output is insufficient.

### Evidence and Governance

Evidence and governance functionality supports traceability and integrity checks across relevant digital-twin workflows.

Evidence enforcement can classify outcomes for allow, review, or block decisions. The platform also exposes evidence-related analytics and dashboard API functionality.

### Reporting and Database

Reporting and database responsibilities support the wider application workflows. SQLite is the configured development database in the supplied environment.

The database configuration is not a claim of a production database deployment.

## 4. Typical Logical Workflow

1. A drawing or document is supplied through an application workflow.
2. Ingestion processes the document and prepares relevant content.
3. Vision and extraction components identify useful drawing information.
4. Geometry operations validate and process spatial information.
5. Digital-twin workflows represent building elements and model changes.
6. Estimation applies explicit quantity and material rules.
7. Review and governance handle uncertainty and evidence requirements.
8. Reporting and API consumers access relevant outputs.

Individual capabilities are implemented and tested as modules. This logical workflow should not be interpreted as a claim that every step is automatically orchestrated in a single production deployment.

## 5. Technology Choices

| Area | Technology |
|---|---|
| Application language | Python 3.13 |
| API | FastAPI |
| Data validation | Pydantic |
| Image processing | OpenCV, Pillow |
| Document processing | pypdf, pypdfium2 |
| OCR | Tesseract, pytesseract |
| Native geometry | C++20 |
| Python/native integration | ctypes |
| Development database | SQLite |
| Testing | pytest |
| Static analysis | Ruff |
| CI | GitHub Actions |

## 6. Engineering Principles

- Deterministic computation for core geometry and estimation rules.
- Explicit validation of inputs and spatial constraints.
- Reproducible and auditable model transitions.
- Human review for uncertain or incomplete results.
- Mock LLM configuration for development without paid model calls.
- Automated tests and static checks for regression prevention.
- Separation of API, domain, and infrastructure responsibilities.

## 7. Scope and Limitations

BuildSight AI is an engineering portfolio project and development platform.

Its implemented modules and automated tests demonstrate engineering capabilities. They do not establish certification for construction use, guaranteed estimation accuracy, production deployment, or autonomous decision-making.

Real project use would require validation against authoritative drawings, project-specific standards, qualified professional review, operational security controls, and deployment-specific testing.
