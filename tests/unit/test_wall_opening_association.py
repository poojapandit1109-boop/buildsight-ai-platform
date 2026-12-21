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
    WallOpeningAssociationError,
    WallOpeningAssociationRequest,
    WallOpeningAssociationResult,
    associate_wall_openings,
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


def make_wall(
    x1,
    y1,
    x2,
    y2,
    orientation="horizontal",
):
    length = ((x2 - x1) ** 2 + (y2 - y1) ** 2) ** 0.5
    return WallAxisCandidate(
        orientation=orientation,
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


def make_request(
    geometries,
    walls,
    page_number=1,
    **overrides,
):
    opening_request = make_opening_request(geometries, page_number)
    opening_response = detect_openings(opening_request)

    values = {
        "wall_axes": make_wall_response(walls, page_number),
        "opening_request": opening_request,
        "opening_response": opening_response,
    }
    values.update(overrides)

    return WallOpeningAssociationRequest(**values)


def test_associates_door_with_horizontal_wall():
    request = make_request(
        [rectangle(50, 0, 150, 200)],
        [make_wall(0, 100, 200, 100)],
    )

    result = associate_wall_openings(request)

    assert result.associated_count == 1
    association = result.associations[0]
    assert association.status == "associated"
    assert association.candidate_type == "door_candidate"
    assert association.wall_candidate_indices == (0,)
    assert association.minimum_perpendicular_distance == 0


def test_associates_window_with_vertical_wall():
    request = make_request(
        [rectangle(0, 90, 200, 170)],
        [make_wall(100, 0, 100, 300, "vertical")],
    )

    result = associate_wall_openings(request)

    assert result.associated_count == 1
    assert result.associations[0].status == "associated"
    assert result.associations[0].wall_candidate_indices == (0,)


def test_associates_opening_with_diagonal_wall_axis():
    request = make_request(
        [rectangle(90, 90, 110, 110)],
        [make_wall(0, 0, 200, 200)],
    )

    result = associate_wall_openings(request)

    assert result.associated_count == 1
    assert result.associations[0].minimum_perpendicular_distance == 0


def test_opening_outside_perpendicular_tolerance_is_unassociated():
    request = make_request(
        [rectangle(90, 130, 110, 330)],
        [make_wall(0, 100, 200, 100)],
        maximum_perpendicular_distance=20,
    )

    result = associate_wall_openings(request)

    assert result.unassociated_count == 1
    assert result.associations[0].wall_candidate_indices == ()
    assert result.associations[0].minimum_perpendicular_distance is None


def test_opening_beyond_wall_endpoint_is_unassociated():
    request = make_request(
        [rectangle(210, 0, 230, 200)],
        [make_wall(0, 100, 200, 100)],
        longitudinal_tolerance=5,
    )

    result = associate_wall_openings(request)

    assert result.unassociated_count == 1


def test_longitudinal_tolerance_allows_near_endpoint():
    request = make_request(
        [rectangle(205, 0, 225, 200)],
        [make_wall(0, 100, 200, 100)],
        longitudinal_tolerance=15,
    )

    result = associate_wall_openings(request)

    assert result.associated_count == 1


def test_opening_matching_two_walls_is_ambiguous():
    request = make_request(
        [rectangle(50, 0, 150, 200)],
        [
            make_wall(0, 100, 200, 100),
            make_wall(0, 120, 200, 120),
        ],
        maximum_perpendicular_distance=25,
    )

    result = associate_wall_openings(request)

    association = result.associations[0]
    assert association.status == "ambiguous"
    assert association.wall_candidate_indices == (0, 1)
    assert result.ambiguous_count == 1


def test_nearest_wall_is_not_selected_when_multiple_walls_match():
    request = make_request(
        [rectangle(50, 0, 150, 200)],
        [
            make_wall(0, 100, 200, 100),
            make_wall(0, 110, 200, 110),
        ],
        maximum_perpendicular_distance=20,
    )

    result = associate_wall_openings(request)

    assert result.associations[0].status == "ambiguous"
    assert len(result.associations[0].wall_candidate_indices) == 2


def test_no_wall_candidates_returns_unassociated():
    request = make_request(
        [rectangle(50, 0, 150, 200)],
        [],
    )

    result = associate_wall_openings(request)

    assert result.opening_count == 1
    assert result.unassociated_count == 1


def test_preserves_opening_geometry_index():
    request = make_request(
        [
            rectangle(0, 0, 5, 5),
            rectangle(50, 0, 150, 200),
        ],
        [make_wall(0, 100, 200, 100)],
    )

    result = associate_wall_openings(request)

    assert result.associations[0].opening_geometry_index == 1


def test_preserves_page_number_and_summary_counts():
    request = make_request(
        [
            rectangle(50, 0, 150, 200),
            rectangle(400, 0, 420, 200),
        ],
        [make_wall(0, 100, 200, 100)],
        page_number=3,
    )

    result = associate_wall_openings(request)

    assert result.page_number == 3
    assert result.opening_count == 2
    assert result.association_count == 2
    assert result.associated_count == 1
    assert result.unassociated_count == 1


def test_rejects_wall_axis_page_mismatch():
    opening_request = make_opening_request([rectangle(50, 0, 150, 200)])
    opening_response = detect_openings(opening_request)

    request = WallOpeningAssociationRequest(
        wall_axes=make_wall_response(
            [make_wall(0, 100, 200, 100)],
            page_number=2,
        ),
        opening_request=opening_request,
        opening_response=opening_response,
    )

    with pytest.raises(WallOpeningAssociationError, match="same page"):
        associate_wall_openings(request)


def test_rejects_opening_response_page_mismatch():
    opening_request = make_opening_request([rectangle(50, 0, 150, 200)])
    opening_response = detect_openings(opening_request).model_copy(update={"page_number": 2})

    request = WallOpeningAssociationRequest(
        wall_axes=make_wall_response([make_wall(0, 100, 200, 100)]),
        opening_request=opening_request,
        opening_response=opening_response,
    )

    with pytest.raises(WallOpeningAssociationError, match="same page"):
        associate_wall_openings(request)


def test_rejects_opening_geometry_count_mismatch():
    opening_request = make_opening_request([rectangle(50, 0, 150, 200)])
    opening_response = detect_openings(opening_request).model_copy(update={"geometry_count": 2})

    request = WallOpeningAssociationRequest(
        wall_axes=make_wall_response([make_wall(0, 100, 200, 100)]),
        opening_request=opening_request,
        opening_response=opening_response,
    )

    with pytest.raises(WallOpeningAssociationError, match="geometry count"):
        associate_wall_openings(request)


def test_rejects_opening_candidate_with_missing_geometry_index():
    opening_request = make_opening_request([rectangle(50, 0, 150, 200)])
    opening_response = detect_openings(opening_request).model_copy(
        update={
            "candidates": (
                detect_openings(opening_request)
                .candidates[0]
                .model_copy(update={"geometry_index": 5}),
            )
        }
    )

    request = WallOpeningAssociationRequest(
        wall_axes=make_wall_response([make_wall(0, 100, 200, 100)]),
        opening_request=opening_request,
        opening_response=opening_response,
    )

    with pytest.raises(WallOpeningAssociationError, match="missing source geometry"):
        associate_wall_openings(request)


def test_rejects_candidate_count_inconsistent_with_collection():
    opening_request = make_opening_request([rectangle(50, 0, 150, 200)])
    opening_response = detect_openings(opening_request).model_copy(update={"candidate_count": 2})

    request = WallOpeningAssociationRequest(
        wall_axes=make_wall_response([make_wall(0, 100, 200, 100)]),
        opening_request=opening_request,
        opening_response=opening_response,
    )

    with pytest.raises(WallOpeningAssociationError, match="candidate count"):
        associate_wall_openings(request)


def test_rejects_invalid_association_tolerance():
    with pytest.raises(ValidationError):
        make_request(
            [rectangle(50, 0, 150, 200)],
            [make_wall(0, 100, 200, 100)],
            maximum_perpendicular_distance=0,
        )


def test_request_and_results_are_immutable():
    request = make_request(
        [rectangle(50, 0, 150, 200)],
        [make_wall(0, 100, 200, 100)],
    )

    with pytest.raises(ValidationError):
        request.longitudinal_tolerance = 20

    result = associate_wall_openings(request)

    with pytest.raises(ValidationError):
        result.associated_count = 10

    with pytest.raises(AttributeError):
        result.associations.append(result.associations[0])


def test_exact_perpendicular_distance_boundary_is_accepted():
    request = make_request(
        [rectangle(50, 20, 150, 220)],
        [make_wall(0, 100, 200, 100)],
        maximum_perpendicular_distance=20,
    )

    result = associate_wall_openings(request)

    assert result.associated_count == 1
    assert result.associations[0].minimum_perpendicular_distance == 20


def test_exact_longitudinal_tolerance_boundary_is_accepted():
    request = make_request(
        [rectangle(210, 0, 230, 200)],
        [make_wall(0, 100, 200, 100)],
        longitudinal_tolerance=20,
    )

    result = associate_wall_openings(request)

    assert result.associated_count == 1


def test_results_are_deterministic():
    request = make_request(
        [
            rectangle(50, 0, 150, 200),
            rectangle(400, 0, 420, 200),
        ],
        [
            make_wall(0, 100, 200, 100),
            make_wall(300, 100, 500, 100),
        ],
    )

    first = associate_wall_openings(request)
    second = associate_wall_openings(request)

    assert first == second


def test_result_model_rejects_inconsistent_status_counts():
    with pytest.raises(ValidationError):
        WallOpeningAssociationResult(
            page_number=1,
            opening_count=1,
            association_count=1,
            associated_count=1,
            ambiguous_count=1,
            unassociated_count=0,
            associations=(),
        )


def test_rejects_opening_candidate_dimension_mismatch():
    opening_request = make_opening_request([rectangle(50, 0, 150, 200)])
    detected = detect_openings(opening_request)

    opening_response = detected.model_copy(
        update={"candidates": (detected.candidates[0].model_copy(update={"width": 90}),)}
    )

    request = WallOpeningAssociationRequest(
        wall_axes=make_wall_response([make_wall(0, 100, 200, 100)]),
        opening_request=opening_request,
        opening_response=opening_response,
    )

    with pytest.raises(
        WallOpeningAssociationError,
        match="dimensions do not match",
    ):
        associate_wall_openings(request)


def test_rejects_wall_length_mismatch():
    wall = make_wall(0, 100, 200, 100).model_copy(update={"length": 150})

    request = make_request(
        [rectangle(50, 0, 150, 200)],
        [wall],
    )

    with pytest.raises(
        WallOpeningAssociationError,
        match="length does not match",
    ):
        associate_wall_openings(request)


def test_result_model_rejects_opening_count_mismatch():
    with pytest.raises(ValidationError, match="Opening count"):
        WallOpeningAssociationResult(
            page_number=1,
            opening_count=2,
            association_count=1,
            associated_count=1,
            ambiguous_count=0,
            unassociated_count=0,
            associations=(),
        )


@pytest.mark.parametrize(
    ("status", "indices", "distance"),
    [
        ("associated", (), None),
        ("associated", (0, 1), 0.0),
        ("ambiguous", (0,), 0.0),
        ("unassociated", (0,), 0.0),
        ("unassociated", (), 0.0),
        ("associated", (0,), None),
    ],
)
def test_association_model_rejects_inconsistent_status(
    status,
    indices,
    distance,
):
    from buildsight.ingestion.wall_opening_association import (
        WallOpeningAssociation,
    )

    with pytest.raises(ValidationError):
        WallOpeningAssociation(
            opening_geometry_index=0,
            candidate_type="door_candidate",
            status=status,
            wall_candidate_indices=indices,
            minimum_perpendicular_distance=distance,
        )


def test_rejects_invalid_wall_length_when_no_openings_are_detected():
    wall = make_wall(0, 100, 200, 100).model_copy(update={"length": 150})

    request = make_request(
        [rectangle(0, 0, 5, 5)],
        [wall],
    )

    assert request.opening_response.candidate_count == 0

    with pytest.raises(
        WallOpeningAssociationError,
        match="length does not match",
    ):
        associate_wall_openings(request)
