from uuid import uuid4

import pytest

from buildsight.ingestion import drawing_dimension_extractor
from buildsight.ingestion.drawing_dimension_extractor import (
    MAX_DIMENSIONS,
    parse_drawing_dimensions,
)
from buildsight.ingestion.drawing_ocr import DrawingOCRError
from buildsight.ingestion.schemas import DrawingOCRPage, DrawingOCRResponse


@pytest.mark.parametrize(
    ("text", "expected_value", "expected_unit", "expected_mm"),
    [
        ("5000 mm", 5000.0, "mm", 5000.0),
        ("250 cm", 250.0, "cm", 2500.0),
        ("3.5 m", 3.5, "m", 3500.0),
        ("12 in", 12.0, "in", 304.8),
        ("2 ft", 2.0, "ft", 609.6),
        ("500 millimeters", 500.0, "mm", 500.0),
        ("1,5 m", 1.5, "m", 1500.0),
    ],
)
def test_parse_metric_and_imperial_dimensions(
    text,
    expected_value,
    expected_unit,
    expected_mm,
):
    dimensions = parse_drawing_dimensions(text, page_number=1)

    assert len(dimensions) == 1
    assert dimensions[0].value == expected_value
    assert dimensions[0].unit == expected_unit
    assert dimensions[0].value_mm == expected_mm
    assert dimensions[0].page_number == 1
    assert dimensions[0].dimension_type == "linear"


def test_parse_feet_and_inches_dimension():
    dimensions = parse_drawing_dimensions(
        "ROOM WIDTH 12'-6\"",
        page_number=2,
    )

    assert len(dimensions) == 1
    assert dimensions[0].value == pytest.approx(12.5)
    assert dimensions[0].unit == "ft"
    assert dimensions[0].value_mm == pytest.approx(3810.0)
    assert dimensions[0].page_number == 2


@pytest.mark.parametrize("marker", ["%%", "DIA"])
def test_parse_diameter_dimension(marker):
    dimensions = parse_drawing_dimensions(
        f"{marker} 200 mm",
        page_number=1,
    )

    assert len(dimensions) == 1
    assert dimensions[0].value == 200
    assert dimensions[0].dimension_type == "diameter"


def test_parse_multiple_dimensions_from_text():
    dimensions = parse_drawing_dimensions(
        "WALL 5000 mm HEIGHT 3000 mm DOOR 900 mm",
        page_number=3,
    )

    assert len(dimensions) == 3
    assert [item.value for item in dimensions] == [5000, 3000, 900]
    assert all(item.page_number == 3 for item in dimensions)


def test_ignore_numbers_without_units():
    dimensions = parse_drawing_dimensions(
        "GRID A1 LEVEL 03 SCALE 1:100",
        page_number=1,
    )

    assert dimensions == []


@pytest.mark.parametrize(
    "text",
    [
        "0 mm",
        "-500 mm",
        "1000000000000 mm",
        "500 unknown",
    ],
)
def test_ignore_invalid_or_unsupported_dimensions(text):
    dimensions = parse_drawing_dimensions(text, page_number=1)

    assert dimensions == []


def test_dimension_count_is_bounded(monkeypatch):
    from buildsight.ingestion import drawing_dimension_extractor

    monkeypatch.setattr(drawing_dimension_extractor, "MAX_DIMENSIONS", 2)

    dimensions = parse_drawing_dimensions(
        "100 mm 200 mm 300 mm",
        page_number=1,
    )

    assert len(dimensions) == 2
    assert len(dimensions) <= MAX_DIMENSIONS


def test_extract_drawing_dimensions_preserves_ocr_metadata(monkeypatch):
    file_id = uuid4()

    ocr_response = DrawingOCRResponse(
        file_id=file_id,
        filename="floor-plan.pdf",
        page_count=2,
        pages=[
            DrawingOCRPage(
                page_number=1,
                text="WALL 5000 mm DOOR 900 mm",
                character_count=27,
                is_empty=False,
                truncated=False,
            ),
            DrawingOCRPage(
                page_number=2,
                text="ROOM HEIGHT 3.5 m",
                character_count=17,
                is_empty=False,
                truncated=False,
            ),
        ],
        total_characters=44,
        truncated=False,
    )

    monkeypatch.setattr(
        drawing_dimension_extractor,
        "extract_drawing_ocr",
        lambda requested_file_id: ocr_response,
    )

    response = drawing_dimension_extractor.extract_drawing_dimensions(file_id)

    assert response.file_id == file_id
    assert response.filename == "floor-plan.pdf"
    assert response.page_count == 2
    assert response.dimension_count == 3
    assert len(response.dimensions) == 3

    assert [item.page_number for item in response.dimensions] == [1, 1, 2]
    assert [item.value_mm for item in response.dimensions] == [
        5000.0,
        900.0,
        3500.0,
    ]


def test_extract_drawing_dimensions_wraps_ocr_errors(monkeypatch):
    file_id = uuid4()

    def raise_ocr_error(requested_file_id):
        raise DrawingOCRError("OCR engine unavailable.")

    monkeypatch.setattr(
        drawing_dimension_extractor,
        "extract_drawing_ocr",
        raise_ocr_error,
    )

    with pytest.raises(
        drawing_dimension_extractor.DrawingDimensionExtractionError,
        match="drawing OCR failed",
    ):
        drawing_dimension_extractor.extract_drawing_dimensions(file_id)


def test_extract_drawing_dimensions_respects_global_limit(monkeypatch):
    file_id = uuid4()

    ocr_response = DrawingOCRResponse(
        file_id=file_id,
        filename="large-plan.pdf",
        page_count=2,
        pages=[
            DrawingOCRPage(
                page_number=1,
                text="100 mm 200 mm",
                character_count=14,
                is_empty=False,
                truncated=False,
            ),
            DrawingOCRPage(
                page_number=2,
                text="300 mm 400 mm",
                character_count=14,
                is_empty=False,
                truncated=False,
            ),
        ],
        total_characters=28,
        truncated=False,
    )

    monkeypatch.setattr(
        drawing_dimension_extractor,
        "extract_drawing_ocr",
        lambda requested_file_id: ocr_response,
    )
    monkeypatch.setattr(
        drawing_dimension_extractor,
        "MAX_DIMENSIONS",
        3,
    )

    response = drawing_dimension_extractor.extract_drawing_dimensions(file_id)

    assert response.dimension_count == 3
    assert [item.value for item in response.dimensions] == [
        100.0,
        200.0,
        300.0,
    ]
