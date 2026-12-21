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
from buildsight.ingestion.wall_opening_pipeline import (
    WallOpeningPipelineError,
    WallOpeningPipelineRequest,
    run_wall_opening_pipeline,
)


def rectangle(x1, y1, x2, y2):
    return {
        "geometry_type": "rectangle",
        "x1": x1,
        "y1": y1,
        "x2": x2,
        "y2": y2,
    }


def wall(x1, y1, x2, y2):
    return WallAxisCandidate(
        orientation="horizontal",
        x1=x1,
        y1=y1,
        x2=x2,
        y2=y2,
        length=x2 - x1,
        source_geometry_indices=(0,),
    )


def make_request(geometries, walls, **overrides):
    opening_request = OpeningDetectionRequest(
        page_number=1,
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

    values = {
        "wall_axes": WallAxisConsolidationResponse(
            page_number=1,
            geometry_count=1,
            candidate_count=len(walls),
            candidates=tuple(walls),
        ),
        "opening_request": opening_request,
        "opening_response": detect_openings(opening_request),
    }

    values.update(overrides)

    return WallOpeningPipelineRequest(**values)


def test_clean_opening_pipeline():
    request = make_request(
        [rectangle(100, 0, 200, 200)],
        [wall(0, 100, 400, 100)],
    )

    result = run_wall_opening_pipeline(request)

    assert result.association_result.associated_count == 1
    assert result.validation_result.opening_count == 1
    assert result.quality_report.review_status == "clear"
    assert result.correction_plan.status == "no_actions"


def test_ambiguous_association_requires_review():
    request = make_request(
        [rectangle(100, 0, 200, 200)],
        [
            wall(0, 100, 400, 100),
            wall(0, 110, 400, 110),
        ],
    )

    result = run_wall_opening_pipeline(request)

    assert result.association_result.ambiguous_count == 1
    assert result.quality_report.warning_count >= 1
    assert result.correction_plan.action_count >= 1


def test_unassociated_opening_requires_review():
    request = make_request(
        [rectangle(100, 0, 200, 200)],
        [],
    )

    result = run_wall_opening_pipeline(request)

    assert result.association_result.unassociated_count == 1
    assert result.quality_report.warning_count >= 1
    assert result.correction_plan.action_count >= 1


def test_overlapping_openings_block_pipeline_result():
    request = make_request(
        [
            rectangle(100, 0, 200, 200),
            rectangle(150, 0, 250, 200),
        ],
        [wall(0, 100, 400, 100)],
    )

    result = run_wall_opening_pipeline(request)

    assert result.quality_report.error_count >= 1
    assert result.quality_report.review_status == "blocked"
    assert result.correction_plan.status == "blocked"


def test_insufficient_wall_end_clearance():
    request = make_request(
        [rectangle(5, 0, 105, 200)],
        [wall(0, 100, 400, 100)],
        minimum_wall_end_clearance=20,
    )

    result = run_wall_opening_pipeline(request)

    assert result.quality_report.warning_count >= 1
    assert result.correction_plan.action_count >= 1


def test_pipeline_is_deterministic():
    request = make_request(
        [rectangle(100, 0, 200, 200)],
        [wall(0, 100, 400, 100)],
    )

    first = run_wall_opening_pipeline(request)
    second = run_wall_opening_pipeline(request)

    assert first == second


def test_pipeline_does_not_modify_input():
    request = make_request(
        [rectangle(100, 0, 200, 200)],
        [wall(0, 100, 400, 100)],
    )

    original = request.model_dump()

    run_wall_opening_pipeline(request)

    assert request.model_dump() == original


def test_pipeline_preserves_page_numbers():
    request = make_request(
        [rectangle(100, 0, 200, 200)],
        [wall(0, 100, 400, 100)],
    )

    result = run_wall_opening_pipeline(request)

    assert result.association_result.page_number == 1
    assert result.validation_result.page_number == 1
    assert result.quality_report.page_number == 1
    assert result.correction_plan.page_number == 1


@pytest.mark.parametrize(
    "field,value",
    [
        ("maximum_perpendicular_distance", 0),
        ("longitudinal_tolerance", -1),
        ("minimum_wall_end_clearance", -1),
        ("overlap_tolerance", -1),
        ("overlap_tolerance", 100_001),
    ],
)
def test_invalid_tolerances_are_rejected(field, value):
    with pytest.raises(ValidationError):
        make_request(
            [rectangle(100, 0, 200, 200)],
            [wall(0, 100, 400, 100)],
            **{field: value},
        )


def test_mismatched_pages_raise_pipeline_error():
    axes = WallAxisConsolidationResponse(
        page_number=2,
        geometry_count=1,
        candidate_count=1,
        candidates=(wall(0, 100, 400, 100),),
    )

    request = make_request(
        [rectangle(100, 0, 200, 200)],
        [],
        wall_axes=axes,
    )

    with pytest.raises(WallOpeningPipelineError):
        run_wall_opening_pipeline(request)
