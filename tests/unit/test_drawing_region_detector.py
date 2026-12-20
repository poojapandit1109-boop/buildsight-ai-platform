import pytest

from buildsight.ingestion.drawing_region_detector import (
    detect_drawing_regions,
)
from buildsight.ingestion.schemas import (
    DrawingGeometryPrimitive,
    DrawingRegionRequest,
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


def analyze(geometries, endpoint_tolerance=1e-6):
    request = DrawingRegionRequest(
        page_number=1,
        geometries=geometries,
        endpoint_tolerance=endpoint_tolerance,
    )

    return detect_drawing_regions(request)


def test_rectangle_produces_one_enclosed_region():
    result = analyze([rectangle(0, 0, 10, 10)])

    assert result.page_number == 1
    assert result.geometry_count == 1
    assert result.region_count == 1

    region = result.regions[0]

    assert region.region_id == 0
    assert region.geometry_indices == [0]
    assert region.area == pytest.approx(100)
    assert region.perimeter == pytest.approx(40)
    assert len(region.vertices) == 4


def test_four_connected_lines_form_one_closed_region():
    result = analyze(
        [
            line(0, 0, 10, 0),
            line(10, 0, 10, 10),
            line(10, 10, 0, 10),
            line(0, 10, 0, 0),
        ]
    )

    assert result.region_count == 1
    assert result.regions[0].geometry_indices == [0, 1, 2, 3]
    assert result.regions[0].area == pytest.approx(100)
    assert result.regions[0].perimeter == pytest.approx(40)


def test_open_chain_does_not_produce_an_enclosed_region():
    result = analyze(
        [
            line(0, 0, 10, 0),
            line(10, 0, 20, 0),
            line(20, 0, 20, 10),
        ]
    )

    assert result.geometry_count == 3
    assert result.region_count == 0
    assert result.regions == []


def test_crossing_diagonals_split_rectangle_into_four_faces():
    result = analyze(
        [
            rectangle(0, 0, 10, 10),
            line(0, 0, 10, 10),
            line(10, 0, 0, 10),
        ]
    )

    assert result.region_count == 4

    areas = sorted(region.area for region in result.regions)

    assert areas == pytest.approx([25, 25, 25, 25])
    assert sum(areas) == pytest.approx(100)


def test_disconnected_rectangles_produce_two_regions():
    result = analyze(
        [
            rectangle(0, 0, 10, 10),
            rectangle(20, 0, 30, 10),
        ]
    )

    assert result.region_count == 2

    areas = sorted(region.area for region in result.regions)

    assert areas == pytest.approx([100, 100])


def test_multiple_open_lines_do_not_create_false_regions():
    result = analyze(
        [
            line(0, 0, 10, 0),
            line(10, 0, 20, 0),
            line(0, 10, 10, 10),
            line(10, 10, 20, 10),
        ]
    )

    assert result.region_count == 0


def test_region_ids_are_deterministic():
    geometries = [
        rectangle(20, 0, 30, 10),
        rectangle(0, 0, 10, 10),
    ]

    first = analyze(geometries)
    second = analyze(geometries)

    assert first.regions == second.regions
    assert [region.region_id for region in first.regions] == [0, 1]
