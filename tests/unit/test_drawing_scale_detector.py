import pytest

from buildsight.ingestion import drawing_scale_detector
from buildsight.ingestion.drawing_scale_detector import parse_drawing_scales


@pytest.mark.parametrize(
    ("text", "expected_numerator", "expected_denominator"),
    [
        ("1:50", 1, 50),
        ("1:100", 1, 100),
        ("1:200", 1, 200),
        ("SCALE 1:100", 1, 100),
        ("SCALE = 1:50", 1, 50),
        ("1 / 100", 1, 100),
    ],
)
def test_parse_supported_scale_annotations(
    text,
    expected_numerator,
    expected_denominator,
):
    scales = parse_drawing_scales(text, page_number=1)

    assert len(scales) == 1
    assert scales[0].numerator == expected_numerator
    assert scales[0].denominator == expected_denominator
    assert scales[0].page_number == 1
    assert scales[0].raw_text == text


def test_parse_multiple_scales_from_page():
    scales = parse_drawing_scales(
        "FLOOR PLAN SCALE 1:100; DETAIL SCALE 1:20",
        page_number=2,
    )

    assert len(scales) == 2
    assert [(item.numerator, item.denominator) for item in scales] == [
        (1, 100),
        (1, 20),
    ]
    assert all(item.page_number == 2 for item in scales)


def test_duplicate_scales_are_removed():
    scales = parse_drawing_scales(
        "SCALE 1:100; SCALE 1:100; 1:50",
        page_number=1,
    )

    assert [(item.numerator, item.denominator) for item in scales] == [
        (1, 100),
        (1, 50),
    ]


@pytest.mark.parametrize(
    "text",
    [
        "0:100",
        "1:0",
        "1001:100",
        "1:100001",
        "-1:100",
        "5000 mm",
        "GRID A1 LEVEL 03",
        "NO SCALE PROVIDED",
    ],
)
def test_invalid_or_unrelated_text_produces_no_scales(text):
    assert parse_drawing_scales(text, page_number=1) == []


def test_invalid_page_number_is_rejected():
    with pytest.raises(ValueError, match="Page number"):
        parse_drawing_scales("SCALE 1:100", page_number=0)


def test_scale_count_is_bounded(monkeypatch):
    monkeypatch.setattr(drawing_scale_detector, "MAX_SCALES", 2)

    scales = parse_drawing_scales(
        "1:10; 1:20; 1:30",
        page_number=1,
    )

    assert len(scales) == 2
    assert [(item.numerator, item.denominator) for item in scales] == [
        (1, 10),
        (1, 20),
    ]


def test_scale_annotation_preserves_original_text():
    scales = parse_drawing_scales(
        "  SCALE = 1:100  ",
        page_number=3,
    )

    assert len(scales) == 1
    assert scales[0].raw_text == "SCALE = 1:100"
    assert scales[0].page_number == 3
