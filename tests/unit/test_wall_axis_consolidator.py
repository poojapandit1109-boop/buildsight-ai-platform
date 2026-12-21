import pytest
from pydantic import ValidationError

from buildsight.ingestion.schemas import DrawingGeometryPrimitive
from buildsight.ingestion.wall_axis_consolidator import (
    WallAxisConsolidationRequest,
    consolidate_wall_axes,
)


def line(x1, y1, x2, y2):
    return DrawingGeometryPrimitive(
        geometry_type="line",
        x1=x1,
        y1=y1,
        x2=x2,
        y2=y2,
    )


def rectangle(x1, y1, x2, y2):
    return DrawingGeometryPrimitive(
        geometry_type="rectangle",
        x1=x1,
        y1=y1,
        x2=x2,
        y2=y2,
    )


def consolidate(geometries, **options):
    return consolidate_wall_axes(
        WallAxisConsolidationRequest(
            page_number=1,
            geometries=geometries,
            **options,
        )
    )


def test_merges_touching_horizontal_segments():
    result = consolidate(
        [line(0, 0, 50, 0), line(50, 0, 100, 0)],
        minimum_axis_length=10,
    )

    assert result.candidate_count == 1
    candidate = result.candidates[0]
    assert candidate.orientation == "horizontal"
    assert candidate.length == pytest.approx(100)
    assert candidate.source_geometry_indices == (0, 1)


def test_merges_overlapping_horizontal_segments():
    result = consolidate(
        [line(0, 0, 70, 0), line(50, 0, 100, 0)],
        minimum_axis_length=10,
    )

    assert result.candidate_count == 1
    assert result.candidates[0].length == pytest.approx(100)
    assert result.candidates[0].source_geometry_indices == (0, 1)


def test_merges_segments_within_endpoint_gap_tolerance():
    result = consolidate(
        [line(0, 0, 50, 0), line(52, 0, 100, 0)],
        minimum_axis_length=10,
        endpoint_gap_tolerance=2,
    )

    assert result.candidate_count == 1
    assert result.candidates[0].length == pytest.approx(100)


def test_keeps_segments_separate_when_gap_exceeds_tolerance():
    result = consolidate(
        [line(0, 0, 50, 0), line(53, 0, 100, 0)],
        minimum_axis_length=10,
        endpoint_gap_tolerance=2,
    )

    assert result.candidate_count == 2


def test_keeps_parallel_lines_outside_collinearity_tolerance_separate():
    result = consolidate(
        [line(0, 0, 100, 0), line(0, 2, 100, 2)],
        minimum_axis_length=10,
        collinearity_tolerance=1,
    )

    assert result.candidate_count == 2


def test_merges_near_collinear_segments_within_tolerance():
    result = consolidate(
        [line(0, 0, 50, 0), line(50, 0.5, 100, 0.5)],
        minimum_axis_length=10,
        collinearity_tolerance=1,
        endpoint_gap_tolerance=2,
    )

    assert result.candidate_count == 1
    assert result.candidates[0].source_geometry_indices == (0, 1)


def test_merges_vertical_segments():
    result = consolidate(
        [line(10, 0, 10, 50), line(10, 50, 10, 100)],
        minimum_axis_length=10,
    )

    assert result.candidate_count == 1
    assert result.candidates[0].orientation == "vertical"
    assert result.candidates[0].length == pytest.approx(100)


def test_supports_reversed_segment_endpoints():
    result = consolidate(
        [line(100, 0, 50, 0), line(50, 0, 0, 0)],
        minimum_axis_length=10,
    )

    assert result.candidate_count == 1
    assert result.candidates[0].length == pytest.approx(100)
    assert result.candidates[0].source_geometry_indices == (0, 1)


def test_ignores_rectangles():
    result = consolidate(
        [rectangle(0, 0, 100, 100), line(0, 0, 100, 0)],
        minimum_axis_length=10,
    )

    assert result.candidate_count == 1
    assert result.candidates[0].source_geometry_indices == (1,)


def test_ignores_diagonal_lines_outside_orientation_tolerance():
    result = consolidate(
        [line(0, 0, 100, 100)],
        minimum_axis_length=10,
    )

    assert result.candidate_count == 0


def test_ignores_lines_below_minimum_length():
    result = consolidate(
        [line(0, 0, 20, 0)],
        minimum_axis_length=100,
    )

    assert result.candidate_count == 0


def test_preserves_original_geometry_indices():
    result = consolidate(
        [
            rectangle(0, 0, 10, 10),
            line(0, 0, 50, 0),
            rectangle(20, 20, 30, 30),
            line(50, 0, 100, 0),
        ],
        minimum_axis_length=10,
    )

    assert result.candidate_count == 1
    assert result.candidates[0].source_geometry_indices == (1, 3)


def test_keeps_disconnected_segments_separate():
    result = consolidate(
        [line(0, 0, 50, 0), line(100, 0, 150, 0)],
        minimum_axis_length=10,
        endpoint_gap_tolerance=1,
    )

    assert result.candidate_count == 2


def test_reports_input_geometry_count_including_ignored_geometry():
    result = consolidate(
        [rectangle(0, 0, 10, 10), line(0, 0, 100, 0)],
        minimum_axis_length=10,
    )

    assert result.geometry_count == 2


def test_rejects_empty_geometry_list():
    with pytest.raises(ValidationError):
        WallAxisConsolidationRequest(page_number=1, geometries=[])


def test_rejects_invalid_page_number():
    with pytest.raises(ValidationError):
        WallAxisConsolidationRequest(
            page_number=21,
            geometries=[line(0, 0, 100, 0)],
        )


def test_rejects_negative_tolerances():
    with pytest.raises(ValidationError):
        WallAxisConsolidationRequest(
            page_number=1,
            geometries=[line(0, 0, 100, 0)],
            endpoint_gap_tolerance=-1,
        )


def test_does_not_merge_different_orientations():
    result = consolidate(
        [line(0, 0, 100, 0), line(100, 0, 100, 100)],
        minimum_axis_length=10,
    )

    assert result.candidate_count == 2


def test_uses_configured_page_number():
    result = consolidate(
        [line(0, 0, 100, 0)],
        minimum_axis_length=10,
    )

    assert result.page_number == 1


def test_keeps_duplicate_source_segments_as_one_candidate():
    result = consolidate(
        [line(0, 0, 100, 0), line(0, 0, 100, 0)],
        minimum_axis_length=10,
    )

    assert result.candidate_count == 1
    assert result.candidates[0].source_geometry_indices == (0, 1)


def test_merges_multiple_clusters_when_a_segment_bridges_them():
    result = consolidate(
        [
            line(0, 0, 40, 0),
            line(60, 0, 100, 0),
            line(40, 0, 60, 0),
        ],
        minimum_axis_length=10,
        endpoint_gap_tolerance=0,
    )

    assert result.candidate_count == 1
    assert result.candidates[0].length == pytest.approx(100)
    assert result.candidates[0].source_geometry_indices == (0, 1, 2)


def test_merges_bridging_segments_when_input_order_is_reversed():
    result = consolidate(
        [
            line(40, 0, 60, 0),
            line(60, 0, 100, 0),
            line(0, 0, 40, 0),
        ],
        minimum_axis_length=10,
        endpoint_gap_tolerance=0,
    )

    assert result.candidate_count == 1
    assert result.candidates[0].length == pytest.approx(100)
    assert result.candidates[0].source_geometry_indices == (0, 1, 2)


def test_merges_multiple_vertical_clusters_when_a_segment_bridges_them():
    result = consolidate(
        [
            line(10, 0, 10, 40),
            line(10, 60, 10, 100),
            line(10, 40, 10, 60),
        ],
        minimum_axis_length=10,
        endpoint_gap_tolerance=0,
    )

    assert result.candidate_count == 1
    assert result.candidates[0].orientation == "vertical"
    assert result.candidates[0].length == pytest.approx(100)
    assert result.candidates[0].source_geometry_indices == (0, 1, 2)
