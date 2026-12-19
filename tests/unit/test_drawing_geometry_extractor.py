import pytest
from pydantic import ValidationError

from buildsight.ingestion.drawing_geometry_extractor import (
    extract_drawing_geometry,
)
from buildsight.ingestion.schemas import (
    DrawingGeometryExtractionRequest,
    DrawingGeometryPrimitive,
)


def test_extract_single_line_geometry():
    request = DrawingGeometryExtractionRequest(
        page_number=1,
        geometries=[
            {
                "geometry_type": "line",
                "x1": 10,
                "y1": 20,
                "x2": 100,
                "y2": 20,
            }
        ],
    )

    response = extract_drawing_geometry(request)

    assert response.page_number == 1
    assert response.geometry_count == 1
    assert response.geometries[0].geometry_type == "line"
    assert response.geometries[0].x1 == 10
    assert response.geometries[0].x2 == 100


def test_extract_single_rectangle_geometry():
    request = DrawingGeometryExtractionRequest(
        page_number=2,
        geometries=[
            {
                "geometry_type": "rectangle",
                "x1": 10,
                "y1": 20,
                "x2": 200,
                "y2": 150,
            }
        ],
    )

    response = extract_drawing_geometry(request)

    assert response.page_number == 2
    assert response.geometry_count == 1
    assert response.geometries[0].geometry_type == "rectangle"


def test_extract_multiple_geometry_primitives():
    request = DrawingGeometryExtractionRequest(
        page_number=1,
        geometries=[
            {
                "geometry_type": "line",
                "x1": 0,
                "y1": 0,
                "x2": 100,
                "y2": 100,
            },
            {
                "geometry_type": "rectangle",
                "x1": 10,
                "y1": 10,
                "x2": 80,
                "y2": 60,
            },
        ],
    )

    response = extract_drawing_geometry(request)

    assert response.geometry_count == 2
    assert len(response.geometries) == 2


def test_extract_geometry_preserves_decimal_coordinates():
    request = DrawingGeometryExtractionRequest(
        page_number=1,
        geometries=[
            {
                "geometry_type": "line",
                "x1": 1.25,
                "y1": 2.5,
                "x2": 10.75,
                "y2": 20.5,
            }
        ],
    )

    response = extract_drawing_geometry(request)

    assert response.geometries[0].x1 == 1.25
    assert response.geometries[0].y2 == 20.5


def test_extract_geometry_supports_negative_coordinates():
    request = DrawingGeometryExtractionRequest(
        page_number=1,
        geometries=[
            {
                "geometry_type": "line",
                "x1": -100,
                "y1": -50,
                "x2": 100,
                "y2": 50,
            }
        ],
    )

    response = extract_drawing_geometry(request)

    assert response.geometries[0].x1 == -100
    assert response.geometries[0].y1 == -50


def test_reject_zero_length_line():
    with pytest.raises(ValidationError):
        DrawingGeometryPrimitive(
            geometry_type="line",
            x1=10,
            y1=20,
            x2=10,
            y2=20,
        )


@pytest.mark.parametrize(
    ("x2", "y2"),
    [
        (10, 100),
        (100, 20),
        (10, 20),
    ],
)
def test_reject_invalid_rectangle_bounds(x2, y2):
    with pytest.raises(ValidationError):
        DrawingGeometryPrimitive(
            geometry_type="rectangle",
            x1=10,
            y1=20,
            x2=x2,
            y2=y2,
        )


def test_reject_unsupported_geometry_type():
    with pytest.raises(ValidationError):
        DrawingGeometryPrimitive(
            geometry_type="circle",
            x1=0,
            y1=0,
            x2=100,
            y2=100,
        )


@pytest.mark.parametrize(
    "coordinate",
    [
        -1_000_001,
        1_000_001,
    ],
)
def test_reject_coordinates_outside_supported_bounds(coordinate):
    with pytest.raises(ValidationError):
        DrawingGeometryPrimitive(
            geometry_type="line",
            x1=coordinate,
            y1=0,
            x2=100,
            y2=100,
        )


def test_reject_empty_geometry_list():
    with pytest.raises(ValidationError):
        DrawingGeometryExtractionRequest(
            page_number=1,
            geometries=[],
        )


@pytest.mark.parametrize("page_number", [0, 21])
def test_reject_page_number_outside_supported_bounds(page_number):
    with pytest.raises(ValidationError):
        DrawingGeometryExtractionRequest(
            page_number=page_number,
            geometries=[
                {
                    "geometry_type": "line",
                    "x1": 0,
                    "y1": 0,
                    "x2": 10,
                    "y2": 10,
                }
            ],
        )


def test_reject_unexpected_geometry_fields():
    with pytest.raises(ValidationError):
        DrawingGeometryPrimitive(
            geometry_type="line",
            x1=0,
            y1=0,
            x2=10,
            y2=10,
            color="red",
        )
