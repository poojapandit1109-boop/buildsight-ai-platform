import pytest
from pydantic import ValidationError

from buildsight.ingestion.drawing_geometry_validator import (
    MAX_RETURNED_ISSUES,
    validate_drawing_geometry,
)
from buildsight.ingestion.schemas import DrawingGeometryValidationRequest


def make_line(x1, y1, x2, y2):
    return {
        "geometry_type": "line",
        "x1": x1,
        "y1": y1,
        "x2": x2,
        "y2": y2,
    }


def make_rectangle(x1, y1, x2, y2):
    return {
        "geometry_type": "rectangle",
        "x1": x1,
        "y1": y1,
        "x2": x2,
        "y2": y2,
    }


def test_validate_reversed_duplicate_lines():
    request = DrawingGeometryValidationRequest(
        page_number=1,
        geometries=[
            make_line(0, 0, 10, 0),
            make_line(10, 0, 0, 0),
        ],
    )

    result = validate_drawing_geometry(request)

    assert result.issue_count == 1
    assert result.issues[0].issue_type == "duplicate_geometry"
    assert result.issues[0].geometry_indices == [0, 1]


def test_validate_duplicate_rectangles():
    request = DrawingGeometryValidationRequest(
        page_number=1,
        geometries=[
            make_rectangle(0, 0, 100, 100),
            make_rectangle(0, 0, 100, 100),
        ],
    )

    result = validate_drawing_geometry(request)

    assert result.issue_count == 2
    assert result.issues[0].issue_type == "duplicate_geometry"
    assert result.issues[1].issue_type == "overlapping_rectangles"


def test_validate_short_line():
    request = DrawingGeometryValidationRequest(
        page_number=1,
        geometries=[make_line(0, 0, 0.5, 0)],
    )

    result = validate_drawing_geometry(request)

    assert result.issue_count == 1
    assert result.issues[0].issue_type == "short_line"
    assert result.issues[0].geometry_indices == [0]


def test_validate_long_line():
    request = DrawingGeometryValidationRequest(
        page_number=1,
        geometries=[make_line(0, 0, 200, 0)],
        maximum_line_length=100,
    )

    result = validate_drawing_geometry(request)

    assert result.issue_count == 1
    assert result.issues[0].issue_type == "long_line"


def test_line_at_threshold_boundaries_is_valid():
    request = DrawingGeometryValidationRequest(
        page_number=1,
        geometries=[
            make_line(0, 0, 1, 0),
            make_line(0, 0, 100, 0),
        ],
        minimum_line_length=1,
        maximum_line_length=100,
    )

    result = validate_drawing_geometry(request)

    assert result.issue_count == 0
    assert result.is_valid is True


def test_validate_overlapping_rectangles():
    request = DrawingGeometryValidationRequest(
        page_number=1,
        geometries=[
            make_rectangle(0, 0, 100, 100),
            make_rectangle(50, 50, 150, 150),
        ],
    )

    result = validate_drawing_geometry(request)

    assert result.issue_count == 1
    assert result.issues[0].issue_type == "overlapping_rectangles"
    assert result.issues[0].geometry_indices == [0, 1]


def test_edge_touching_rectangles_are_not_overlapping():
    request = DrawingGeometryValidationRequest(
        page_number=1,
        geometries=[
            make_rectangle(0, 0, 100, 100),
            make_rectangle(100, 0, 200, 100),
        ],
    )

    result = validate_drawing_geometry(request)

    assert result.issue_count == 0
    assert result.is_valid is True


def test_separate_rectangles_are_not_overlapping():
    request = DrawingGeometryValidationRequest(
        page_number=1,
        geometries=[
            make_rectangle(0, 0, 100, 100),
            make_rectangle(110, 110, 200, 200),
        ],
    )

    result = validate_drawing_geometry(request)

    assert result.issue_count == 0


def test_duplicate_detection_can_be_disabled():
    request = DrawingGeometryValidationRequest(
        page_number=1,
        geometries=[
            make_line(0, 0, 10, 0),
            make_line(10, 0, 0, 0),
        ],
        check_duplicates=False,
    )

    result = validate_drawing_geometry(request)

    assert result.issue_count == 0


def test_rectangle_overlap_detection_can_be_disabled():
    request = DrawingGeometryValidationRequest(
        page_number=1,
        geometries=[
            make_rectangle(0, 0, 100, 100),
            make_rectangle(50, 50, 150, 150),
        ],
        check_rectangle_overlaps=False,
    )

    result = validate_drawing_geometry(request)

    assert result.issue_count == 0


def test_validation_preserves_original_geometry_indices():
    request = DrawingGeometryValidationRequest(
        page_number=1,
        geometries=[
            make_rectangle(0, 0, 100, 100),
            make_line(0, 0, 10, 0),
            make_rectangle(50, 50, 150, 150),
        ],
    )

    result = validate_drawing_geometry(request)

    overlap = next(issue for issue in result.issues if issue.issue_type == "overlapping_rectangles")

    assert overlap.geometry_indices == [0, 2]


def test_validation_returns_valid_result_without_issues():
    request = DrawingGeometryValidationRequest(
        page_number=2,
        geometries=[
            make_line(0, 0, 10, 0),
            make_rectangle(20, 20, 100, 100),
        ],
    )

    result = validate_drawing_geometry(request)

    assert result.page_number == 2
    assert result.geometry_count == 2
    assert result.issue_count == 0
    assert result.is_valid is True
    assert result.issues_truncated is False
    assert result.issues == []


def test_validation_caps_returned_issues():
    geometries = [make_rectangle(0, 0, 100, 100) for _ in range(202)]

    request = DrawingGeometryValidationRequest(
        page_number=1,
        geometries=geometries,
        check_duplicates=False,
    )

    result = validate_drawing_geometry(request)

    expected_count = 202 * 201 // 2

    assert result.issue_count == expected_count
    assert len(result.issues) == MAX_RETURNED_ISSUES
    assert result.issues_truncated is True
    assert result.is_valid is False


@pytest.mark.parametrize(
    ("minimum", "maximum"),
    [
        (10, 10),
        (20, 10),
        (100, 1),
    ],
)
def test_reject_invalid_line_length_thresholds(minimum, maximum):
    with pytest.raises(ValidationError):
        DrawingGeometryValidationRequest(
            page_number=1,
            geometries=[make_line(0, 0, 10, 0)],
            minimum_line_length=minimum,
            maximum_line_length=maximum,
        )


def test_reject_unexpected_validation_request_fields():
    with pytest.raises(ValidationError):
        DrawingGeometryValidationRequest(
            page_number=1,
            geometries=[make_line(0, 0, 10, 0)],
            allow_all=True,
        )
