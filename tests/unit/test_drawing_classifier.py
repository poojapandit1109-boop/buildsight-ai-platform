import numpy as np
import pytest
from pydantic import ValidationError

from buildsight.vision.drawing_classifier import (
    DrawingClassificationError,
    DrawingPageFeatures,
    DrawingPageType,
    classify_drawing_page,
    extract_drawing_page_features,
)


def blank_image(height=400, width=600):
    return np.full((height, width), 255, dtype=np.uint8)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("FLOOR PLAN LEVEL 1", DrawingPageType.FLOOR_PLAN),
        ("NORTH ELEVATION", DrawingPageType.ELEVATION),
        ("SECTION A-A", DrawingPageType.SECTION),
        ("STRUCTURAL FOUNDATION DRAWING", DrawingPageType.STRUCTURAL),
        ("TYPICAL DETAIL DRAWING", DrawingPageType.DETAIL),
    ],
)
def test_classifies_supported_drawing_categories(text, expected):
    result = classify_drawing_page(blank_image(), text)

    assert result.drawing_type == expected
    assert result.requires_manual_review is False
    assert result.confidence >= 0.50
    assert result.method == "deterministic_heuristic"
    assert result.evidence


def test_empty_ocr_returns_unknown_and_requires_review():
    result = classify_drawing_page(blank_image())

    assert result.drawing_type == DrawingPageType.UNKNOWN
    assert result.requires_manual_review is True
    assert result.confidence == 0
    assert result.evidence == ()


def test_unrelated_ocr_returns_unknown():
    result = classify_drawing_page(
        blank_image(),
        "PROJECT NUMBER 12345 REVISION A",
    )

    assert result.drawing_type == DrawingPageType.UNKNOWN
    assert result.requires_manual_review is True


def test_ambiguous_ocr_returns_unknown():
    result = classify_drawing_page(
        blank_image(),
        "FLOOR PLAN ELEVATION",
    )

    assert result.drawing_type == DrawingPageType.UNKNOWN
    assert result.requires_manual_review is True


def test_keyword_matching_is_case_insensitive():
    result = classify_drawing_page(
        blank_image(),
        "north elevation",
    )

    assert result.drawing_type == DrawingPageType.ELEVATION


def test_keyword_matching_uses_word_boundaries():
    result = classify_drawing_page(
        blank_image(),
        "PLANNING DOCUMENT",
    )

    assert result.drawing_type == DrawingPageType.UNKNOWN


def test_generic_room_terms_alone_return_unknown():
    result = classify_drawing_page(
        blank_image(),
        "ROOM DOOR WINDOW",
    )

    assert result.drawing_type == DrawingPageType.UNKNOWN
    assert result.requires_manual_review is True
    assert result.category_scores["floor_plan"] < 0.50


def test_section_detail_is_classified_as_detail():
    result = classify_drawing_page(
        blank_image(),
        "SECTION DETAIL A-A",
    )

    assert result.drawing_type == DrawingPageType.DETAIL
    assert result.requires_manual_review is False


def test_cross_section_detail_is_classified_as_detail():
    result = classify_drawing_page(
        blank_image(),
        "CROSS SECTION DETAIL A-A",
    )

    assert result.drawing_type == DrawingPageType.DETAIL
    assert result.requires_manual_review is False


def test_floor_plan_keyword_beats_generic_room_terms():
    result = classify_drawing_page(
        blank_image(),
        "FLOOR PLAN ROOM DOOR WINDOW",
    )

    assert result.drawing_type == DrawingPageType.FLOOR_PLAN


def test_foundation_plan_is_structural():
    result = classify_drawing_page(
        blank_image(),
        "FOUNDATION PLAN",
    )

    assert result.drawing_type == DrawingPageType.STRUCTURAL


def test_visual_features_report_original_dimensions():
    image = blank_image(height=300, width=500)

    features = extract_drawing_page_features(image)

    assert features.width == 500
    assert features.height == 300
    assert features.aspect_ratio == pytest.approx(500 / 300)


def test_visual_features_are_bounded():
    image = blank_image()

    features = extract_drawing_page_features(image)

    assert 0 <= features.foreground_ratio <= 1
    assert 0 <= features.edge_density <= 1
    assert 0 <= features.horizontal_line_ratio <= 1
    assert 0 <= features.vertical_line_ratio <= 1
    assert 0 <= features.diagonal_line_ratio <= 1


def test_line_ratios_sum_to_one_when_lines_exist():
    image = blank_image()

    image[100, 50:500] = 0
    image[50:350, 200] = 0
    image[50:350, 400] = 0

    features = extract_drawing_page_features(image)

    assert features.line_count > 0

    total = (
        features.horizontal_line_ratio + features.vertical_line_ratio + features.diagonal_line_ratio
    )
    assert total == pytest.approx(1.0)


def test_supports_rgb_images():
    image = np.full((300, 400, 3), 255, dtype=np.uint8)

    result = classify_drawing_page(image, "NORTH ELEVATION")

    assert result.drawing_type == DrawingPageType.ELEVATION


def test_supports_rgba_images():
    image = np.full((300, 400, 4), 255, dtype=np.uint8)

    result = classify_drawing_page(image, "SECTION A-A")

    assert result.drawing_type == DrawingPageType.SECTION


def test_supports_single_channel_images():
    image = np.full((300, 400, 1), 255, dtype=np.uint8)

    result = classify_drawing_page(image, "DETAIL DRAWING")

    assert result.drawing_type == DrawingPageType.DETAIL


@pytest.mark.parametrize(
    "image",
    [
        None,
        "not an image",
        np.zeros((10, 10), dtype=np.float32),
        np.zeros((10, 10), dtype=bool),
        np.zeros((10, 10, 2), dtype=np.uint8),
        np.zeros((10, 10, 5), dtype=np.uint8),
        np.zeros((0, 10), dtype=np.uint8),
    ],
)
def test_rejects_invalid_images(image):
    with pytest.raises(DrawingClassificationError):
        extract_drawing_page_features(image)


def test_rejects_oversized_image_dimensions():
    image = np.zeros((8001, 10), dtype=np.uint8)

    with pytest.raises(DrawingClassificationError, match="dimensions"):
        extract_drawing_page_features(image)


def test_rejects_excessive_pixel_count():
    image = np.zeros((7000, 7000), dtype=np.uint8)

    with pytest.raises(DrawingClassificationError, match="pixel count"):
        extract_drawing_page_features(image)


@pytest.mark.parametrize(
    "text",
    [
        None,
        123,
        [],
    ],
)
def test_rejects_non_string_ocr(text):
    with pytest.raises(DrawingClassificationError, match="string"):
        classify_drawing_page(blank_image(), text)


def test_rejects_oversized_ocr_text():
    text = "A" * 20_001

    with pytest.raises(DrawingClassificationError, match="character limit"):
        classify_drawing_page(blank_image(), text)


def test_classifier_does_not_modify_input_image():
    image = blank_image()
    original = image.copy()

    classify_drawing_page(image, "FLOOR PLAN")

    np.testing.assert_array_equal(image, original)


def test_result_contains_all_category_scores():
    result = classify_drawing_page(blank_image(), "FLOOR PLAN")

    expected = {
        "floor_plan",
        "elevation",
        "section",
        "structural",
        "detail",
    }

    assert set(result.category_scores) == expected


def test_result_is_immutable():
    result = classify_drawing_page(blank_image(), "FLOOR PLAN")

    with pytest.raises(ValidationError):
        result.drawing_type = DrawingPageType.DETAIL


def test_feature_model_rejects_extra_fields():
    with pytest.raises(ValidationError):
        DrawingPageFeatures(
            width=100,
            height=100,
            aspect_ratio=1,
            foreground_ratio=0,
            edge_density=0,
            line_count=0,
            horizontal_line_ratio=0,
            vertical_line_ratio=0,
            diagonal_line_ratio=0,
            unexpected=True,
        )


def test_feature_model_rejects_invalid_ratios():
    with pytest.raises(ValidationError):
        DrawingPageFeatures(
            width=100,
            height=100,
            aspect_ratio=1,
            foreground_ratio=1.5,
            edge_density=0,
            line_count=0,
            horizontal_line_ratio=0,
            vertical_line_ratio=0,
            diagonal_line_ratio=0,
        )


def test_confidence_is_documented_as_heuristic_strength():
    result = classify_drawing_page(blank_image(), "NORTH ELEVATION")

    assert result.confidence == 0.99
    assert result.method == "deterministic_heuristic"
