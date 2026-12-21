import pytest
from pydantic import ValidationError

from buildsight.ingestion.opening_detector import (
    OpeningDetectionRequest,
    detect_openings,
)
from buildsight.ingestion.wall_axis_consolidator import (
    WallAxisCandidate,
    WallAxisConsolidationResponse,
)
from buildsight.ingestion.wall_opening_association import (
    WallOpeningAssociationRequest,
    associate_wall_openings,
)
from buildsight.ingestion.wall_opening_validator import (
    WallOpeningValidationError,
    WallOpeningValidationRequest,
    WallOpeningValidationResult,
    validate_wall_openings,
)


def rectangle(x1, y1, x2, y2):
    return {
        "geometry_type": "rectangle",
        "x1": x1,
        "y1": y1,
        "x2": x2,
        "y2": y2,
    }


def make_opening_request(geometries, page_number=1):
    return OpeningDetectionRequest(
        page_number=page_number,
        geometries=geometries,
        minimum_opening_area=100,
        door_min_width=80,
        door_max_width=120,
        door_min_height=180,
        door_max_height=240,
        window_min_width=100,
        window_max_width=300,
        window_min_height=40,
        window_max_height=100,
    )


def make_wall(x1, y1, x2, y2):
    length = ((x2 - x1) ** 2 + (y2 - y1) ** 2) ** 0.5

    return WallAxisCandidate(
        orientation="horizontal" if abs(y2 - y1) <= abs(x2 - x1) else "vertical",
        x1=x1,
        y1=y1,
        x2=x2,
        y2=y2,
        length=length,
        source_geometry_indices=(0,),
    )


def make_wall_response(walls, page_number=1):
    return WallAxisConsolidationResponse(
        page_number=page_number,
        geometry_count=1,
        candidate_count=len(walls),
        candidates=tuple(walls),
    )


def make_validation_request(
    geometries,
    walls,
    page_number=1,
    association_overrides=None,
    **validation_overrides,
):
    opening_request = make_opening_request(geometries, page_number)
    opening_response = detect_openings(opening_request)
    wall_axes = make_wall_response(walls, page_number)

    association_values = {
        "wall_axes": wall_axes,
        "opening_request": opening_request,
        "opening_response": opening_response,
    }

    if association_overrides:
        association_values.update(association_overrides)

    association_request = WallOpeningAssociationRequest(**association_values)
    association_result = associate_wall_openings(association_request)

    values = {
        "wall_axes": wall_axes,
        "opening_request": opening_request,
        "opening_response": opening_response,
        "association_result": association_result,
    }
    values.update(validation_overrides)

    return WallOpeningValidationRequest(**values)


def test_valid_opening_has_no_findings():
    request = make_validation_request(
        [rectangle(50, 0, 150, 200)],
        [make_wall(0, 100, 300, 100)],
        minimum_wall_end_clearance=20,
    )

    result = validate_wall_openings(request)

    assert result.opening_count == 1
    assert result.finding_count == 0
    assert result.findings == ()


def test_flags_opening_too_close_to_wall_start():
    request = make_validation_request(
        [rectangle(10, 0, 110, 200)],
        [make_wall(0, 100, 300, 100)],
        minimum_wall_end_clearance=20,
    )

    result = validate_wall_openings(request)

    assert result.insufficient_clearance_count == 1
    finding = result.findings[0]
    assert finding.issue == "insufficient_wall_end_clearance"
    assert finding.measured_value == 10


def test_flags_opening_too_close_to_wall_end():
    request = make_validation_request(
        [rectangle(210, 0, 290, 200)],
        [make_wall(0, 100, 300, 100)],
        minimum_wall_end_clearance=20,
    )

    result = validate_wall_openings(request)

    assert result.insufficient_clearance_count == 1
    assert result.findings[0].measured_value == 10


def test_accepts_opening_at_exact_clearance_threshold():
    request = make_validation_request(
        [rectangle(20, 0, 120, 200)],
        [make_wall(0, 100, 300, 100)],
        minimum_wall_end_clearance=20,
    )

    result = validate_wall_openings(request)

    assert result.insufficient_clearance_count == 0


def test_detects_overlapping_openings_on_same_wall():
    request = make_validation_request(
        [
            rectangle(50, 0, 150, 200),
            rectangle(100, 0, 200, 200),
        ],
        [make_wall(0, 100, 300, 100)],
    )

    result = validate_wall_openings(request)

    overlap_findings = [
        finding for finding in result.findings if finding.issue == "overlapping_openings"
    ]

    assert result.overlap_count == 2
    assert len(overlap_findings) == 2
    assert overlap_findings[0].related_opening_geometry_indices == (1,)
    assert overlap_findings[1].related_opening_geometry_indices == (0,)


def test_does_not_flag_touching_openings_as_overlapping():
    request = make_validation_request(
        [
            rectangle(50, 0, 150, 200),
            rectangle(150, 0, 250, 200),
        ],
        [make_wall(0, 100, 300, 100)],
    )

    result = validate_wall_openings(request)

    assert result.overlap_count == 0


def test_overlap_tolerance_allows_small_intersection():
    request = make_validation_request(
        [
            rectangle(50, 0, 150, 200),
            rectangle(145, 0, 245, 200),
        ],
        [make_wall(0, 100, 300, 100)],
        overlap_tolerance=5,
    )

    result = validate_wall_openings(request)

    assert result.overlap_count == 0


def test_overlap_above_tolerance_is_reported():
    request = make_validation_request(
        [
            rectangle(50, 0, 150, 200),
            rectangle(140, 0, 240, 200),
        ],
        [make_wall(0, 100, 300, 100)],
        overlap_tolerance=5,
    )

    result = validate_wall_openings(request)

    assert result.overlap_count == 2


def test_overlapping_openings_on_different_walls_are_not_compared():
    request = make_validation_request(
        [
            rectangle(50, 0, 150, 200),
            rectangle(50, 400, 150, 600),
        ],
        [
            make_wall(0, 100, 300, 100),
            make_wall(0, 500, 300, 500),
        ],
    )

    result = validate_wall_openings(request)

    assert result.overlap_count == 0


def test_reports_ambiguous_association():
    request = make_validation_request(
        [rectangle(50, 0, 150, 200)],
        [
            make_wall(0, 100, 300, 100),
            make_wall(0, 110, 300, 110),
        ],
        association_overrides={
            "maximum_perpendicular_distance": 20,
        },
    )

    result = validate_wall_openings(request)

    assert result.ambiguous_count == 1
    assert result.findings[0].issue == "ambiguous_association"


def test_reports_unassociated_opening():
    request = make_validation_request(
        [rectangle(50, 0, 150, 200)],
        [make_wall(0, 500, 300, 500)],
    )

    result = validate_wall_openings(request)

    assert result.unassociated_count == 1
    assert result.findings[0].issue == "unassociated_opening"


def test_preserves_page_number():
    request = make_validation_request(
        [rectangle(50, 0, 150, 200)],
        [make_wall(0, 100, 300, 100)],
        page_number=3,
    )

    result = validate_wall_openings(request)

    assert result.page_number == 3


def test_rejects_mismatched_page_numbers():
    request = make_validation_request(
        [rectangle(50, 0, 150, 200)],
        [make_wall(0, 100, 300, 100)],
    )

    invalid_axes = make_wall_response(
        [make_wall(0, 100, 300, 100)],
        page_number=2,
    )

    invalid_request = request.model_copy(update={"wall_axes": invalid_axes})

    with pytest.raises(WallOpeningValidationError, match="same page"):
        validate_wall_openings(invalid_request)


def test_rejects_association_with_missing_wall_index():
    request = make_validation_request(
        [rectangle(50, 0, 150, 200)],
        [make_wall(0, 100, 300, 100)],
    )

    association = request.association_result.associations[0]
    invalid_association = association.model_copy(update={"wall_candidate_indices": (5,)})
    invalid_result = request.association_result.model_copy(
        update={"associations": (invalid_association,)}
    )
    invalid_request = request.model_copy(update={"association_result": invalid_result})

    with pytest.raises(WallOpeningValidationError, match="missing wall"):
        validate_wall_openings(invalid_request)


def test_rejects_duplicate_association_indices():
    request = make_validation_request(
        [rectangle(50, 0, 150, 200)],
        [make_wall(0, 100, 300, 100)],
    )

    association = request.association_result.associations[0]
    duplicate_result = request.association_result.model_copy(
        update={"associations": (association, association)}
    )
    invalid_request = request.model_copy(update={"association_result": duplicate_result})

    with pytest.raises(WallOpeningValidationError):
        validate_wall_openings(invalid_request)


def test_rejects_opening_dimensions_that_do_not_match_source():
    request = make_validation_request(
        [rectangle(50, 0, 150, 200)],
        [make_wall(0, 100, 300, 100)],
    )

    opening = request.opening_response.candidates[0].model_copy(update={"width": 99})
    invalid_response = request.opening_response.model_copy(update={"candidates": (opening,)})
    invalid_request = request.model_copy(update={"opening_response": invalid_response})

    with pytest.raises(WallOpeningValidationError, match="dimensions"):
        validate_wall_openings(invalid_request)


def test_projects_opening_extent_on_diagonal_wall():
    request = make_validation_request(
        [rectangle(40, 40, 60, 60)],
        [make_wall(0, 0, 200, 200)],
        minimum_wall_end_clearance=1,
    )

    result = validate_wall_openings(request)

    assert result.opening_count == 1
    assert result.finding_count == 0


def test_flags_opening_near_diagonal_wall_endpoint():
    request = make_validation_request(
        [rectangle(0, 0, 20, 20)],
        [make_wall(0, 0, 200, 200)],
        minimum_wall_end_clearance=20,
    )

    result = validate_wall_openings(request)

    assert result.insufficient_clearance_count == 1


def test_validates_multiple_openings_deterministically():
    geometries = [
        rectangle(50, 0, 150, 200),
        rectangle(100, 0, 200, 200),
        rectangle(220, 0, 320, 200),
    ]

    request = make_validation_request(
        geometries,
        [make_wall(0, 100, 400, 100)],
    )

    first = validate_wall_openings(request)
    second = validate_wall_openings(request)

    assert first == second
    assert first.overlap_count == 2


def test_result_rejects_inconsistent_finding_count():
    with pytest.raises(ValidationError):
        WallOpeningValidationResult(
            page_number=1,
            opening_count=1,
            finding_count=1,
            ambiguous_count=0,
            unassociated_count=0,
            insufficient_clearance_count=0,
            overlap_count=0,
            findings=(),
        )


def test_request_rejects_negative_clearance():
    with pytest.raises(ValidationError):
        WallOpeningValidationRequest(
            wall_axes=make_wall_response([make_wall(0, 100, 300, 100)]),
            opening_request=make_opening_request([rectangle(50, 0, 150, 200)]),
            opening_response=detect_openings(make_opening_request([rectangle(50, 0, 150, 200)])),
            association_result=associate_wall_openings(
                __import__(
                    "buildsight.ingestion.wall_opening_association",
                    fromlist=["WallOpeningAssociationRequest"],
                ).WallOpeningAssociationRequest(
                    wall_axes=make_wall_response([make_wall(0, 100, 300, 100)]),
                    opening_request=make_opening_request([rectangle(50, 0, 150, 200)]),
                    opening_response=detect_openings(
                        make_opening_request([rectangle(50, 0, 150, 200)])
                    ),
                )
            ),
            minimum_wall_end_clearance=-1,
        )


def test_request_rejects_negative_overlap_tolerance():
    with pytest.raises(ValidationError):
        make_validation_request(
            [rectangle(50, 0, 150, 200)],
            [make_wall(0, 100, 300, 100)],
            overlap_tolerance=-1,
        )


def test_rejects_opening_candidate_with_missing_geometry_index():
    request = make_validation_request(
        [rectangle(50, 0, 150, 200)],
        [make_wall(0, 100, 300, 100)],
    )

    invalid_opening = request.opening_response.candidates[0].model_copy(
        update={"geometry_index": 5}
    )
    invalid_response = request.opening_response.model_copy(
        update={"candidates": (invalid_opening,)}
    )
    invalid_request = request.model_copy(update={"opening_response": invalid_response})

    with pytest.raises(
        WallOpeningValidationError,
        match="missing source geometry",
    ):
        validate_wall_openings(invalid_request)


def test_rejects_inconsistent_association_summary_counts():
    request = make_validation_request(
        [rectangle(50, 0, 150, 200)],
        [make_wall(0, 100, 300, 100)],
    )

    invalid_result = request.association_result.model_copy(update={"associated_count": 0})
    invalid_request = request.model_copy(update={"association_result": invalid_result})

    with pytest.raises(
        WallOpeningValidationError,
        match="summary counts",
    ):
        validate_wall_openings(invalid_request)


def test_rejects_negative_opening_geometry_index():
    request = make_validation_request(
        [rectangle(50, 0, 150, 200)],
        [make_wall(0, 100, 300, 100)],
    )

    invalid_opening = request.opening_response.candidates[0].model_copy(
        update={"geometry_index": -1}
    )
    invalid_response = request.opening_response.model_copy(
        update={"candidates": (invalid_opening,)}
    )

    with pytest.raises(
        WallOpeningValidationError,
        match="missing source geometry",
    ):
        validate_wall_openings(request.model_copy(update={"opening_response": invalid_response}))


def test_rejects_negative_wall_candidate_index():
    request = make_validation_request(
        [rectangle(50, 0, 150, 200)],
        [make_wall(0, 100, 300, 100)],
    )

    association = request.association_result.associations[0].model_copy(
        update={"wall_candidate_indices": (-1,)}
    )
    invalid_result = request.association_result.model_copy(update={"associations": (association,)})

    with pytest.raises(
        WallOpeningValidationError,
        match="missing wall candidate",
    ):
        validate_wall_openings(request.model_copy(update={"association_result": invalid_result}))


def test_does_not_flag_disjoint_rectangles_with_overlapping_projections():
    request = make_validation_request(
        [
            rectangle(50, 0, 150, 200),
            rectangle(50, 210, 150, 410),
        ],
        [make_wall(0, 100, 300, 100)],
        association_overrides={"maximum_perpendicular_distance": 250},
    )

    result = validate_wall_openings(request)

    assert result.overlap_count == 0
    assert not any(finding.issue == "overlapping_openings" for finding in result.findings)
