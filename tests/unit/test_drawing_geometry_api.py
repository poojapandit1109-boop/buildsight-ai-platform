from fastapi.testclient import TestClient

from buildsight.api.app import create_app
from buildsight.api.routes import drawings, inspection
from buildsight.ingestion.drawing_component_detector import (
    DrawingComponentDetectionError,
)
from buildsight.ingestion.drawing_geometry_analyzer import (
    DrawingGeometryAnalysisError,
)
from buildsight.ingestion.drawing_geometry_classifier import (
    DrawingGeometryClassificationError,
)
from buildsight.ingestion.drawing_geometry_extractor import (
    DrawingGeometryExtractionError,
)
from buildsight.ingestion.drawing_geometry_validator import (
    DrawingGeometryValidationError,
)
from buildsight.ingestion.drawing_spatial_relationship_detector import (
    DrawingSpatialRelationshipError,
)
from buildsight.ingestion.schemas import (
    DrawingGeometryAnalysisResponse,
    DrawingGeometryExtractionRequest,
    DrawingGeometryExtractionResponse,
    DrawingGeometryValidationRequest,
    DrawingGeometryValidationResponse,
)


def create_client(tmp_path, monkeypatch):
    """Create an API client with an isolated upload directory."""

    monkeypatch.setattr(drawings, "UPLOAD_DIRECTORY", tmp_path)

    return TestClient(create_app())


def test_geometry_api_extracts_line_and_rectangle(
    tmp_path,
    monkeypatch,
):
    """Return validated line and rectangle geometry primitives."""

    client = create_client(tmp_path, monkeypatch)

    response = client.post(
        "/drawings/geometry/extract",
        json={
            "page_number": 1,
            "geometries": [
                {
                    "geometry_type": "line",
                    "x1": 10,
                    "y1": 20,
                    "x2": 100,
                    "y2": 20,
                },
                {
                    "geometry_type": "rectangle",
                    "x1": 20,
                    "y1": 30,
                    "x2": 200,
                    "y2": 150,
                },
            ],
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["page_number"] == 1
    assert data["geometry_count"] == 2
    assert len(data["geometries"]) == 2
    assert data["geometries"][0]["geometry_type"] == "line"
    assert data["geometries"][1]["geometry_type"] == "rectangle"


def test_geometry_api_rejects_zero_length_line(
    tmp_path,
    monkeypatch,
):
    """Reject geometry containing a zero-length line."""

    client = create_client(tmp_path, monkeypatch)

    response = client.post(
        "/drawings/geometry/extract",
        json={
            "page_number": 1,
            "geometries": [
                {
                    "geometry_type": "line",
                    "x1": 10,
                    "y1": 20,
                    "x2": 10,
                    "y2": 20,
                }
            ],
        },
    )

    assert response.status_code == 422


def test_geometry_api_rejects_unexpected_fields(
    tmp_path,
    monkeypatch,
):
    """Reject unexpected geometry request fields."""

    client = create_client(tmp_path, monkeypatch)

    response = client.post(
        "/drawings/geometry/extract",
        json={
            "page_number": 1,
            "geometries": [
                {
                    "geometry_type": "line",
                    "x1": 0,
                    "y1": 0,
                    "x2": 100,
                    "y2": 100,
                    "color": "red",
                }
            ],
        },
    )

    assert response.status_code == 422


def test_geometry_api_rejects_empty_geometry_list(
    tmp_path,
    monkeypatch,
):
    """Reject requests without geometry primitives."""

    client = create_client(tmp_path, monkeypatch)

    response = client.post(
        "/drawings/geometry/extract",
        json={
            "page_number": 1,
            "geometries": [],
        },
    )

    assert response.status_code == 422


def test_geometry_api_maps_service_errors_to_422(
    tmp_path,
    monkeypatch,
):
    """Map geometry service failures to HTTP 422."""

    client = create_client(tmp_path, monkeypatch)

    def raise_geometry_error(
        request: DrawingGeometryExtractionRequest,
    ) -> DrawingGeometryExtractionResponse:
        raise DrawingGeometryExtractionError("Geometry extraction failed.")

    monkeypatch.setattr(
        inspection,
        "extract_drawing_geometry",
        raise_geometry_error,
    )

    response = client.post(
        "/drawings/geometry/extract",
        json={
            "page_number": 1,
            "geometries": [
                {
                    "geometry_type": "line",
                    "x1": 0,
                    "y1": 0,
                    "x2": 100,
                    "y2": 100,
                }
            ],
        },
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "http_422"
    assert response.json()["error"]["message"] == "Request failed"
    assert response.json()["request_id"]


def test_geometry_api_analyzes_line_and_rectangle(
    tmp_path,
    monkeypatch,
):
    """Return calculated measurements and aggregate geometry statistics."""

    client = create_client(tmp_path, monkeypatch)

    response = client.post(
        "/drawings/geometry/analyze",
        json={
            "page_number": 1,
            "geometries": [
                {
                    "geometry_type": "line",
                    "x1": 10,
                    "y1": 20,
                    "x2": 100,
                    "y2": 20,
                },
                {
                    "geometry_type": "rectangle",
                    "x1": 20,
                    "y1": 30,
                    "x2": 200,
                    "y2": 150,
                },
            ],
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["page_number"] == 1
    assert data["geometry_count"] == 2
    assert data["line_count"] == 1
    assert data["rectangle_count"] == 1
    assert data["total_line_length"] == 90
    assert data["total_rectangle_area"] == 21600
    assert data["total_rectangle_perimeter"] == 600
    assert data["measurement_unit"] == "drawing_units"

    assert data["geometries"][0] == {
        "geometry_type": "line",
        "length": 90,
    }

    assert data["geometries"][1] == {
        "geometry_type": "rectangle",
        "width": 180,
        "height": 120,
        "area": 21600,
        "perimeter": 600,
    }


def test_geometry_api_analysis_rejects_zero_length_line(
    tmp_path,
    monkeypatch,
):
    """Reject invalid geometry before analysis."""

    client = create_client(tmp_path, monkeypatch)

    response = client.post(
        "/drawings/geometry/analyze",
        json={
            "page_number": 1,
            "geometries": [
                {
                    "geometry_type": "line",
                    "x1": 10,
                    "y1": 20,
                    "x2": 10,
                    "y2": 20,
                }
            ],
        },
    )

    assert response.status_code == 422


def test_geometry_api_maps_analysis_service_errors_to_422(
    tmp_path,
    monkeypatch,
):
    """Map geometry analysis service failures to HTTP 422."""

    client = create_client(tmp_path, monkeypatch)

    def raise_analysis_error(
        request: DrawingGeometryExtractionRequest,
    ) -> DrawingGeometryAnalysisResponse:
        raise DrawingGeometryAnalysisError("Geometry analysis failed.")

    monkeypatch.setattr(
        inspection,
        "analyze_drawing_geometry",
        raise_analysis_error,
    )

    response = client.post(
        "/drawings/geometry/analyze",
        json={
            "page_number": 1,
            "geometries": [
                {
                    "geometry_type": "line",
                    "x1": 0,
                    "y1": 0,
                    "x2": 100,
                    "y2": 100,
                }
            ],
        },
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "http_422"
    assert response.json()["error"]["message"] == "Request failed"
    assert response.json()["request_id"]


def test_geometry_api_validates_duplicates_and_overlaps(
    tmp_path,
    monkeypatch,
):
    """Report duplicate lines and overlapping rectangles."""

    client = create_client(tmp_path, monkeypatch)

    response = client.post(
        "/drawings/geometry/validate",
        json={
            "page_number": 1,
            "geometries": [
                {
                    "geometry_type": "line",
                    "x1": 0,
                    "y1": 0,
                    "x2": 100,
                    "y2": 0,
                },
                {
                    "geometry_type": "line",
                    "x1": 100,
                    "y1": 0,
                    "x2": 0,
                    "y2": 0,
                },
                {
                    "geometry_type": "rectangle",
                    "x1": 0,
                    "y1": 0,
                    "x2": 100,
                    "y2": 100,
                },
                {
                    "geometry_type": "rectangle",
                    "x1": 50,
                    "y1": 50,
                    "x2": 150,
                    "y2": 150,
                },
            ],
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["page_number"] == 1
    assert data["geometry_count"] == 4
    assert data["issue_count"] == 2
    assert data["is_valid"] is False
    assert data["issues_truncated"] is False

    assert [issue["issue_type"] for issue in data["issues"]] == [
        "duplicate_geometry",
        "overlapping_rectangles",
    ]

    assert data["issues"][0]["severity"] == "warning"
    assert data["issues"][0]["geometry_indices"] == [0, 1]
    assert data["issues"][1]["geometry_indices"] == [2, 3]


def test_geometry_api_returns_valid_result_without_issues(
    tmp_path,
    monkeypatch,
):
    """Return a valid result when no quality issues are detected."""

    client = create_client(tmp_path, monkeypatch)

    response = client.post(
        "/drawings/geometry/validate",
        json={
            "page_number": 2,
            "geometries": [
                {
                    "geometry_type": "line",
                    "x1": 0,
                    "y1": 0,
                    "x2": 10,
                    "y2": 0,
                },
                {
                    "geometry_type": "rectangle",
                    "x1": 20,
                    "y1": 20,
                    "x2": 100,
                    "y2": 100,
                },
            ],
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["page_number"] == 2
    assert data["geometry_count"] == 2
    assert data["issue_count"] == 0
    assert data["is_valid"] is True
    assert data["issues_truncated"] is False
    assert data["issues"] == []


def test_geometry_api_rejects_invalid_thresholds(
    tmp_path,
    monkeypatch,
):
    """Reject a maximum line threshold not exceeding the minimum."""

    client = create_client(tmp_path, monkeypatch)

    response = client.post(
        "/drawings/geometry/validate",
        json={
            "page_number": 1,
            "minimum_line_length": 100,
            "maximum_line_length": 100,
            "geometries": [
                {
                    "geometry_type": "line",
                    "x1": 0,
                    "y1": 0,
                    "x2": 200,
                    "y2": 0,
                }
            ],
        },
    )

    assert response.status_code == 422


def test_geometry_validation_api_rejects_unexpected_fields(
    tmp_path,
    monkeypatch,
):
    """Reject unexpected fields in geometry validation requests."""

    client = create_client(tmp_path, monkeypatch)

    response = client.post(
        "/drawings/geometry/validate",
        json={
            "page_number": 1,
            "unexpected_field": "not allowed",
            "geometries": [
                {
                    "geometry_type": "line",
                    "x1": 0,
                    "y1": 0,
                    "x2": 100,
                    "y2": 0,
                }
            ],
        },
    )

    assert response.status_code == 422


def test_geometry_validation_api_maps_service_errors_to_422(
    tmp_path,
    monkeypatch,
):
    """Map geometry validation service failures to HTTP 422."""

    client = create_client(tmp_path, monkeypatch)

    def raise_validation_error(
        request: DrawingGeometryValidationRequest,
    ) -> DrawingGeometryValidationResponse:
        raise DrawingGeometryValidationError("Geometry validation failed.")

    monkeypatch.setattr(
        inspection,
        "validate_drawing_geometry",
        raise_validation_error,
    )

    response = client.post(
        "/drawings/geometry/validate",
        json={
            "page_number": 1,
            "geometries": [
                {
                    "geometry_type": "line",
                    "x1": 0,
                    "y1": 0,
                    "x2": 100,
                    "y2": 0,
                }
            ],
        },
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "http_422"
    assert response.json()["error"]["message"] == "Request failed"
    assert response.json()["request_id"]


def test_geometry_api_classifies_mixed_geometry(
    tmp_path,
    monkeypatch,
):
    """Return deterministic orientation and shape classifications."""

    client = create_client(tmp_path, monkeypatch)

    response = client.post(
        "/drawings/geometry/classify",
        json={
            "page_number": 2,
            "geometries": [
                {
                    "geometry_type": "line",
                    "x1": 0,
                    "y1": 0,
                    "x2": 100,
                    "y2": 0,
                },
                {
                    "geometry_type": "line",
                    "x1": 10,
                    "y1": 0,
                    "x2": 10,
                    "y2": 100,
                },
                {
                    "geometry_type": "rectangle",
                    "x1": 0,
                    "y1": 0,
                    "x2": 200,
                    "y2": 100,
                },
                {
                    "geometry_type": "rectangle",
                    "x1": 0,
                    "y1": 0,
                    "x2": 100,
                    "y2": 200,
                },
            ],
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["page_number"] == 2
    assert data["geometry_count"] == 4

    assert data["classifications"][0]["orientation"] == "horizontal"
    assert data["classifications"][0]["angle_degrees"] == 0

    assert data["classifications"][1]["orientation"] == "vertical"
    assert data["classifications"][1]["angle_degrees"] == 90

    assert data["classifications"][2]["shape_class"] == "wide"
    assert data["classifications"][2]["aspect_ratio"] == 2

    assert data["classifications"][3]["shape_class"] == "tall"
    assert data["classifications"][3]["aspect_ratio"] == 0.5


def test_geometry_api_classification_uses_custom_thresholds(
    tmp_path,
    monkeypatch,
):
    """Apply caller-provided orientation and rectangle thresholds."""

    client = create_client(tmp_path, monkeypatch)

    response = client.post(
        "/drawings/geometry/classify",
        json={
            "page_number": 1,
            "line_angle_tolerance_degrees": 15,
            "rectangle_square_ratio_tolerance": 2,
            "geometries": [
                {
                    "geometry_type": "line",
                    "x1": 0,
                    "y1": 0,
                    "x2": 100,
                    "y2": 10,
                },
                {
                    "geometry_type": "rectangle",
                    "x1": 0,
                    "y1": 0,
                    "x2": 150,
                    "y2": 100,
                },
            ],
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["classifications"][0]["orientation"] == "horizontal"
    assert data["classifications"][1]["shape_class"] == "square_like"


def test_geometry_api_classification_rejects_empty_geometry(
    tmp_path,
    monkeypatch,
):
    """Reject classification requests without geometry primitives."""

    client = create_client(tmp_path, monkeypatch)

    response = client.post(
        "/drawings/geometry/classify",
        json={
            "page_number": 1,
            "geometries": [],
        },
    )

    assert response.status_code == 422


def test_geometry_api_classification_rejects_invalid_threshold(
    tmp_path,
    monkeypatch,
):
    """Reject classification thresholds outside configured bounds."""

    client = create_client(tmp_path, monkeypatch)

    response = client.post(
        "/drawings/geometry/classify",
        json={
            "page_number": 1,
            "line_angle_tolerance_degrees": 50,
            "geometries": [
                {
                    "geometry_type": "line",
                    "x1": 0,
                    "y1": 0,
                    "x2": 100,
                    "y2": 100,
                }
            ],
        },
    )

    assert response.status_code == 422


def test_geometry_api_maps_classification_service_errors_to_422(
    tmp_path,
    monkeypatch,
):
    """Map geometry classification service failures to HTTP 422."""

    client = create_client(tmp_path, monkeypatch)

    def raise_classification_error(request):
        raise DrawingGeometryClassificationError("Geometry classification failed.")

    monkeypatch.setattr(
        inspection,
        "classify_drawing_geometry",
        raise_classification_error,
    )

    response = client.post(
        "/drawings/geometry/classify",
        json={
            "page_number": 1,
            "geometries": [
                {
                    "geometry_type": "line",
                    "x1": 0,
                    "y1": 0,
                    "x2": 100,
                    "y2": 0,
                }
            ],
        },
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "http_422"
    assert response.json()["request_id"]


def test_geometry_api_detects_component_candidates(
    tmp_path,
    monkeypatch,
):
    """Detect evidence-backed candidates from supplied geometry."""

    client = create_client(tmp_path, monkeypatch)

    response = client.post(
        "/drawings/geometry/detect",
        json={
            "page_number": 1,
            "geometries": [
                {
                    "geometry_type": "line",
                    "x1": 0,
                    "y1": 0,
                    "x2": 200,
                    "y2": 0,
                },
                {
                    "geometry_type": "line",
                    "x1": 20,
                    "y1": 10,
                    "x2": 20,
                    "y2": 210,
                },
                {
                    "geometry_type": "rectangle",
                    "x1": 0,
                    "y1": 0,
                    "x2": 200,
                    "y2": 100,
                },
                {
                    "geometry_type": "line",
                    "x1": 0,
                    "y1": 0,
                    "x2": 200,
                    "y2": 200,
                },
            ],
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["page_number"] == 1
    assert data["geometry_count"] == 4
    assert data["candidate_count"] == 3

    candidates = data["candidates"]

    assert [candidate["geometry_index"] for candidate in candidates] == [
        0,
        1,
        2,
    ]

    assert candidates[0]["candidate_type"] == "wall_axis_candidate"
    assert candidates[0]["orientation"] == "horizontal"
    assert candidates[0]["length"] == 200

    assert candidates[1]["candidate_type"] == "wall_axis_candidate"
    assert candidates[1]["orientation"] == "vertical"
    assert candidates[1]["length"] == 200

    assert candidates[2]["candidate_type"] == "rectangular_feature_candidate"
    assert candidates[2]["area"] == 20000
    assert candidates[2]["aspect_ratio"] == 2


def test_geometry_api_returns_empty_candidate_list_when_no_match(
    tmp_path,
    monkeypatch,
):
    """Return a valid empty result when no geometry meets detection rules."""

    client = create_client(tmp_path, monkeypatch)

    response = client.post(
        "/drawings/geometry/detect",
        json={
            "page_number": 1,
            "minimum_wall_axis_length": 500,
            "minimum_rectangle_area": 50000,
            "geometries": [
                {
                    "geometry_type": "line",
                    "x1": 0,
                    "y1": 0,
                    "x2": 100,
                    "y2": 100,
                },
                {
                    "geometry_type": "rectangle",
                    "x1": 0,
                    "y1": 0,
                    "x2": 100,
                    "y2": 100,
                },
            ],
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["geometry_count"] == 2
    assert data["candidate_count"] == 0
    assert data["candidates"] == []


def test_geometry_api_rejects_invalid_detection_threshold(
    tmp_path,
    monkeypatch,
):
    """Reject detection thresholds outside configured bounds."""

    client = create_client(tmp_path, monkeypatch)

    response = client.post(
        "/drawings/geometry/detect",
        json={
            "page_number": 1,
            "line_angle_tolerance_degrees": 50,
            "geometries": [
                {
                    "geometry_type": "line",
                    "x1": 0,
                    "y1": 0,
                    "x2": 100,
                    "y2": 0,
                }
            ],
        },
    )

    assert response.status_code == 422


def test_geometry_api_maps_detection_service_errors_to_422(
    tmp_path,
    monkeypatch,
):
    """Map component detection service failures to HTTP 422."""

    client = create_client(tmp_path, monkeypatch)

    def raise_detection_error(request):
        raise DrawingComponentDetectionError("Component detection failed.")

    monkeypatch.setattr(
        inspection,
        "detect_drawing_components",
        raise_detection_error,
    )

    response = client.post(
        "/drawings/geometry/detect",
        json={
            "page_number": 1,
            "geometries": [
                {
                    "geometry_type": "line",
                    "x1": 0,
                    "y1": 0,
                    "x2": 100,
                    "y2": 0,
                }
            ],
        },
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "http_422"
    assert response.json()["request_id"]


def test_geometry_api_detects_spatial_relationships(
    tmp_path,
    monkeypatch,
):
    """Return spatial relationships between supplied geometry primitives."""

    client = create_client(tmp_path, monkeypatch)

    response = client.post(
        "/drawings/geometry/relationships",
        json={
            "page_number": 1,
            "geometries": [
                {
                    "geometry_type": "line",
                    "x1": 0,
                    "y1": 0,
                    "x2": 100,
                    "y2": 100,
                },
                {
                    "geometry_type": "line",
                    "x1": 0,
                    "y1": 100,
                    "x2": 100,
                    "y2": 0,
                },
            ],
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["page_number"] == 1
    assert data["geometry_count"] == 2
    assert data["relationship_count"] >= 1
    assert data["relationships_truncated"] is False

    assert {
        "geometry_index_a": 0,
        "geometry_index_b": 1,
        "relationship_type": "intersects",
    } in data["relationships"]


def test_geometry_api_rejects_empty_spatial_relationship_input(
    tmp_path,
    monkeypatch,
):
    """Reject spatial relationship requests without geometries."""

    client = create_client(tmp_path, monkeypatch)

    response = client.post(
        "/drawings/geometry/relationships",
        json={
            "page_number": 1,
            "geometries": [],
        },
    )

    assert response.status_code == 422


def test_geometry_api_rejects_excessive_spatial_relationship_input(
    tmp_path,
    monkeypatch,
):
    """Reject more than 300 geometries before pairwise analysis."""

    client = create_client(tmp_path, monkeypatch)

    geometries = [
        {
            "geometry_type": "line",
            "x1": index,
            "y1": 0,
            "x2": index + 1,
            "y2": 0,
        }
        for index in range(301)
    ]

    response = client.post(
        "/drawings/geometry/relationships",
        json={
            "page_number": 1,
            "geometries": geometries,
        },
    )

    assert response.status_code == 422


def test_geometry_api_maps_spatial_relationship_service_errors_to_422(
    tmp_path,
    monkeypatch,
):
    """Map spatial relationship service failures to HTTP 422."""

    client = create_client(tmp_path, monkeypatch)

    def raise_relationship_error(request):
        raise DrawingSpatialRelationshipError("Spatial relationship detection failed.")

    monkeypatch.setattr(
        inspection,
        "detect_drawing_spatial_relationships",
        raise_relationship_error,
    )

    response = client.post(
        "/drawings/geometry/relationships",
        json={
            "page_number": 1,
            "geometries": [
                {
                    "geometry_type": "line",
                    "x1": 0,
                    "y1": 0,
                    "x2": 100,
                    "y2": 100,
                }
            ],
        },
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "http_422"
    assert response.json()["request_id"]
