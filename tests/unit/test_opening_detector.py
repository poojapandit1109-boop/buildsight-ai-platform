import pytest
from pydantic import ValidationError

from buildsight.ingestion.opening_detector import (
    OpeningDetectionRequest,
    detect_openings,
)


def make_request(geometries, **overrides):
    values = {
        "page_number": 1,
        "geometries": geometries,
        "minimum_opening_area": 100,
        "door_min_width": 80,
        "door_max_width": 120,
        "door_min_height": 180,
        "door_max_height": 240,
        "window_min_width": 100,
        "window_max_width": 300,
        "window_min_height": 40,
        "window_max_height": 100,
    }
    values.update(overrides)
    return OpeningDetectionRequest(**values)


def rectangle(x1, y1, x2, y2):
    return {
        "geometry_type": "rectangle",
        "x1": x1,
        "y1": y1,
        "x2": x2,
        "y2": y2,
    }


def line(x1, y1, x2, y2):
    return {
        "geometry_type": "line",
        "x1": x1,
        "y1": y1,
        "x2": x2,
        "y2": y2,
    }


def test_detects_door_candidate_from_configured_dimensions():
    request = make_request([rectangle(0, 0, 100, 200)])

    response = detect_openings(request)

    assert response.candidate_count == 1
    candidate = response.candidates[0]
    assert candidate.geometry_index == 0
    assert candidate.candidate_type == "door_candidate"
    assert candidate.width == 100
    assert candidate.height == 200
    assert candidate.area == 20_000
    assert "matches_configured_door_dimensions" in candidate.evidence


def test_detects_window_candidate_from_configured_dimensions():
    request = make_request([rectangle(0, 0, 200, 80)])

    response = detect_openings(request)

    assert response.candidate_count == 1
    candidate = response.candidates[0]
    assert candidate.candidate_type == "window_candidate"
    assert candidate.width == 200
    assert candidate.height == 80
    assert "matches_configured_window_dimensions" in candidate.evidence


def test_unmatched_rectangle_remains_unclassified():
    request = make_request([rectangle(0, 0, 50, 50)])

    response = detect_openings(request)

    assert response.candidate_count == 1
    candidate = response.candidates[0]
    assert candidate.candidate_type == "unclassified_opening_candidate"
    assert "no_unique_dimension_rule_match" in candidate.evidence


def test_overlapping_dimension_rules_remain_unclassified():
    request = make_request(
        [rectangle(0, 0, 100, 200)],
        window_min_width=90,
        window_max_width=110,
        window_min_height=190,
        window_max_height=210,
    )

    response = detect_openings(request)

    candidate = response.candidates[0]
    assert candidate.candidate_type == "unclassified_opening_candidate"
    assert "matches_multiple_dimension_rules" in candidate.evidence


def test_ignores_line_geometry():
    request = make_request([line(0, 0, 200, 0)])

    response = detect_openings(request)

    assert response.geometry_count == 1
    assert response.candidate_count == 0
    assert response.candidates == ()


def test_ignores_rectangle_below_minimum_area():
    request = make_request(
        [rectangle(0, 0, 10, 10)],
        minimum_opening_area=101,
    )

    response = detect_openings(request)

    assert response.candidate_count == 0


def test_accepts_rectangle_at_exact_minimum_area():
    request = make_request(
        [rectangle(0, 0, 10, 10)],
        minimum_opening_area=100,
    )

    response = detect_openings(request)

    assert response.candidate_count == 1


def test_accepts_exact_door_dimension_boundaries():
    request = make_request(
        [rectangle(0, 0, 80, 180)],
    )

    response = detect_openings(request)

    assert response.candidates[0].candidate_type == "door_candidate"


def test_accepts_exact_window_dimension_boundaries():
    request = make_request(
        [rectangle(0, 0, 100, 40)],
    )

    response = detect_openings(request)

    assert response.candidates[0].candidate_type == "window_candidate"


def test_preserves_original_geometry_indices():
    request = make_request(
        [
            line(0, 0, 200, 0),
            rectangle(0, 0, 100, 200),
            line(10, 10, 10, 200),
            rectangle(0, 0, 200, 80),
        ]
    )

    response = detect_openings(request)

    assert [item.geometry_index for item in response.candidates] == [1, 3]


def test_preserves_page_number_and_geometry_count():
    request = make_request(
        [rectangle(0, 0, 100, 200)],
        page_number=5,
    )

    response = detect_openings(request)

    assert response.page_number == 5
    assert response.geometry_count == 1


def test_multiple_candidates_are_returned_in_input_order():
    request = make_request(
        [
            rectangle(0, 0, 100, 200),
            rectangle(0, 0, 200, 80),
            rectangle(0, 0, 50, 50),
        ]
    )

    response = detect_openings(request)

    assert [candidate.candidate_type for candidate in response.candidates] == [
        "door_candidate",
        "window_candidate",
        "unclassified_opening_candidate",
    ]


def test_results_are_deterministic():
    request = make_request(
        [
            rectangle(0, 0, 100, 200),
            rectangle(0, 0, 200, 80),
        ]
    )

    first = detect_openings(request)
    second = detect_openings(request)

    assert first == second


@pytest.mark.parametrize(
    ("minimum", "maximum"),
    [
        ("door_min_width", "door_max_width"),
        ("door_min_height", "door_max_height"),
        ("window_min_width", "window_max_width"),
        ("window_min_height", "window_max_height"),
    ],
)
def test_rejects_reversed_dimension_ranges(minimum, maximum):
    with pytest.raises(ValidationError):
        make_request(
            [rectangle(0, 0, 100, 200)],
            **{minimum: 200, maximum: 100},
        )


def test_rejects_empty_geometry_input():
    with pytest.raises(ValidationError):
        make_request([])


def test_rejects_invalid_page_number():
    with pytest.raises(ValidationError):
        make_request(
            [rectangle(0, 0, 100, 200)],
            page_number=21,
        )


def test_rejects_unknown_request_fields():
    with pytest.raises(ValidationError):
        make_request(
            [rectangle(0, 0, 100, 200)],
            unexpected_field=True,
        )


def test_rejects_zero_area_rectangle_at_geometry_validation():
    with pytest.raises(ValidationError):
        make_request(
            [
                {
                    "geometry_type": "rectangle",
                    "x1": 0,
                    "y1": 0,
                    "x2": 0,
                    "y2": 100,
                }
            ]
        )


def test_rejects_excessive_geometry_count():
    geometries = [rectangle(0, 0, 100, 200) for _ in range(301)]

    with pytest.raises(ValidationError):
        make_request(geometries)


def test_request_and_response_models_are_immutable():
    request = make_request([rectangle(0, 0, 100, 200)])
    response = detect_openings(request)

    with pytest.raises(ValidationError):
        request.page_number = 2

    with pytest.raises(ValidationError):
        response.page_number = 2

    with pytest.raises(ValidationError):
        response.candidates[0].width = 500

    assert isinstance(request.geometries, tuple)

    with pytest.raises(AttributeError):
        request.geometries.append(rectangle(0, 0, 100, 200))


def test_accepts_maximum_valid_rectangle_area():
    request = make_request(
        [rectangle(-1_000_000, -1_000_000, 1_000_000, 1_000_000)],
        minimum_opening_area=1_000_000_000_000,
    )

    response = detect_openings(request)

    assert response.candidate_count == 1
    assert response.candidates[0].area == 4_000_000_000_000
    assert response.candidates[0].candidate_type == "unclassified_opening_candidate"
