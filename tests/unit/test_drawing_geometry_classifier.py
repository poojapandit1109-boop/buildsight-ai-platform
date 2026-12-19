import pytest
from pydantic import ValidationError

from buildsight.ingestion.drawing_geometry_classifier import (
    classify_drawing_geometry,
)
from buildsight.ingestion.schemas import (
    DrawingGeometryClassificationRequest,
)


def make_request(geometries, **kwargs):
    return DrawingGeometryClassificationRequest(
        page_number=1,
        geometries=geometries,
        **kwargs,
    )


def test_classifies_horizontal_line():
    request = make_request(
        [
            {
                "geometry_type": "line",
                "x1": 0,
                "y1": 10,
                "x2": 100,
                "y2": 10,
            }
        ]
    )

    result = classify_drawing_geometry(request)

    classification = result.classifications[0]

    assert classification.orientation == "horizontal"
    assert classification.angle_degrees == pytest.approx(0.0)
    assert classification.shape_class is None


def test_classifies_vertical_line():
    request = make_request(
        [
            {
                "geometry_type": "line",
                "x1": 10,
                "y1": 0,
                "x2": 10,
                "y2": 100,
            }
        ]
    )

    result = classify_drawing_geometry(request)

    classification = result.classifications[0]

    assert classification.orientation == "vertical"
    assert classification.angle_degrees == pytest.approx(90.0)


def test_classifies_diagonal_line():
    request = make_request(
        [
            {
                "geometry_type": "line",
                "x1": 0,
                "y1": 0,
                "x2": 3,
                "y2": 4,
            }
        ]
    )

    result = classify_drawing_geometry(request)

    classification = result.classifications[0]

    assert classification.orientation == "diagonal"
    assert classification.angle_degrees == pytest.approx(53.130102)


def test_classification_is_independent_of_line_direction():
    request = make_request(
        [
            {
                "geometry_type": "line",
                "x1": 100,
                "y1": 100,
                "x2": 0,
                "y2": 0,
            }
        ]
    )

    result = classify_drawing_geometry(request)

    classification = result.classifications[0]

    assert classification.orientation == "diagonal"
    assert classification.angle_degrees == pytest.approx(45.0)


def test_line_at_angular_tolerance_boundary_is_horizontal():
    request = make_request(
        [
            {
                "geometry_type": "line",
                "x1": 0,
                "y1": 0,
                "x2": 1,
                "y2": 1,
            }
        ],
        line_angle_tolerance_degrees=45.0,
    )

    result = classify_drawing_geometry(request)

    assert result.classifications[0].orientation == "horizontal"


def test_line_outside_angular_tolerance_is_diagonal():
    request = make_request(
        [
            {
                "geometry_type": "line",
                "x1": 0,
                "y1": 0,
                "x2": 100,
                "y2": 10,
            }
        ],
        line_angle_tolerance_degrees=5.0,
    )

    result = classify_drawing_geometry(request)

    assert result.classifications[0].orientation == "diagonal"


def test_classifies_square_like_rectangle():
    request = make_request(
        [
            {
                "geometry_type": "rectangle",
                "x1": 0,
                "y1": 0,
                "x2": 100,
                "y2": 100,
            }
        ]
    )

    result = classify_drawing_geometry(request)

    classification = result.classifications[0]

    assert classification.shape_class == "square_like"
    assert classification.aspect_ratio == pytest.approx(1.0)
    assert classification.orientation is None


def test_classifies_wide_rectangle():
    request = make_request(
        [
            {
                "geometry_type": "rectangle",
                "x1": 0,
                "y1": 0,
                "x2": 200,
                "y2": 100,
            }
        ]
    )

    result = classify_drawing_geometry(request)

    classification = result.classifications[0]

    assert classification.shape_class == "wide"
    assert classification.aspect_ratio == pytest.approx(2.0)


def test_classifies_tall_rectangle():
    request = make_request(
        [
            {
                "geometry_type": "rectangle",
                "x1": 0,
                "y1": 0,
                "x2": 100,
                "y2": 200,
            }
        ]
    )

    result = classify_drawing_geometry(request)

    classification = result.classifications[0]

    assert classification.shape_class == "tall"
    assert classification.aspect_ratio == pytest.approx(0.5)


def test_rectangle_at_ratio_threshold_is_square_like():
    request = make_request(
        [
            {
                "geometry_type": "rectangle",
                "x1": 0,
                "y1": 0,
                "x2": 110,
                "y2": 100,
            }
        ]
    )

    result = classify_drawing_geometry(request)

    assert result.classifications[0].shape_class == "square_like"


def test_custom_rectangle_ratio_threshold():
    request = make_request(
        [
            {
                "geometry_type": "rectangle",
                "x1": 0,
                "y1": 0,
                "x2": 150,
                "y2": 100,
            }
        ],
        rectangle_square_ratio_tolerance=2.0,
    )

    result = classify_drawing_geometry(request)

    assert result.classifications[0].shape_class == "square_like"


def test_classifies_mixed_geometry_and_preserves_indices():
    request = make_request(
        [
            {
                "geometry_type": "rectangle",
                "x1": 0,
                "y1": 0,
                "x2": 100,
                "y2": 100,
            },
            {
                "geometry_type": "line",
                "x1": 0,
                "y1": 0,
                "x2": 100,
                "y2": 0,
            },
            {
                "geometry_type": "rectangle",
                "x1": 0,
                "y1": 0,
                "x2": 100,
                "y2": 200,
            },
        ]
    )

    result = classify_drawing_geometry(request)

    assert result.page_number == 1
    assert result.geometry_count == 3
    assert [item.geometry_index for item in result.classifications] == [
        0,
        1,
        2,
    ]
    assert [item.geometry_type for item in result.classifications] == [
        "rectangle",
        "line",
        "rectangle",
    ]


def test_rejects_empty_geometry_list():
    with pytest.raises(ValidationError):
        make_request([])


def test_rejects_invalid_line_angle_tolerance():
    with pytest.raises(ValidationError):
        make_request(
            [
                {
                    "geometry_type": "line",
                    "x1": 0,
                    "y1": 0,
                    "x2": 10,
                    "y2": 10,
                }
            ],
            line_angle_tolerance_degrees=46.0,
        )


def test_rejects_invalid_rectangle_ratio_tolerance():
    with pytest.raises(ValidationError):
        make_request(
            [
                {
                    "geometry_type": "rectangle",
                    "x1": 0,
                    "y1": 0,
                    "x2": 10,
                    "y2": 10,
                }
            ],
            rectangle_square_ratio_tolerance=1.0,
        )


def test_rejects_unexpected_request_fields():
    with pytest.raises(ValidationError):
        DrawingGeometryClassificationRequest(
            page_number=1,
            geometries=[
                {
                    "geometry_type": "line",
                    "x1": 0,
                    "y1": 0,
                    "x2": 10,
                    "y2": 10,
                }
            ],
            unexpected_field=True,
        )
