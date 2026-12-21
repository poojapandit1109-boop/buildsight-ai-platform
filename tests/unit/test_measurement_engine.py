import pytest

from buildsight.geometry.measurement_engine import (
    MeasurementError,
    MeasurementType,
    measure_length,
    measure_rectangle_area,
    measure_rectangle_perimeter,
)
from buildsight.native_geometry import (
    LineSegment2D,
    Point2D,
    Rectangle2D,
)


def line(x1=0.0, y1=0.0, x2=20.0, y2=0.0):
    return LineSegment2D(
        Point2D(x1, y1),
        Point2D(x2, y2),
    )


def rectangle(x1=0.0, y1=0.0, x2=20.0, y2=10.0):
    return Rectangle2D(
        Point2D(x1, y1),
        Point2D(x2, y2),
    )


def test_measures_real_world_length_at_scale_1_to_100():
    result = measure_length(line(), 1, 100)

    assert result.measurement_type == MeasurementType.LENGTH
    assert result.drawing_value == pytest.approx(20)
    assert result.real_world_value_base_units == pytest.approx(2000)
    assert result.real_world_value == pytest.approx(2)
    assert result.output_unit == "m"


def test_measures_length_in_feet():
    result = measure_length(line(), 1, 100, "ft")

    assert result.real_world_value == pytest.approx(2000 / 304.8)
    assert result.output_unit == "ft"


def test_measures_rectangle_area_with_squared_scale():
    result = measure_rectangle_area(rectangle(), 1, 100)

    assert result.measurement_type == MeasurementType.AREA
    assert result.drawing_value == pytest.approx(200)
    assert result.real_world_value_base_units == pytest.approx(2_000_000)
    assert result.real_world_value == pytest.approx(2)
    assert result.output_unit == "m\u00b2"


def test_measures_rectangle_area_in_square_feet():
    result = measure_rectangle_area(rectangle(), 1, 100, "ft")

    assert result.real_world_value == pytest.approx(2_000_000 / (304.8**2))
    assert result.output_unit == "ft\u00b2"


def test_measures_rectangle_perimeter():
    result = measure_rectangle_perimeter(rectangle(), 1, 100)

    assert result.measurement_type == MeasurementType.PERIMETER
    assert result.drawing_value == pytest.approx(60)
    assert result.real_world_value_base_units == pytest.approx(6000)
    assert result.real_world_value == pytest.approx(6)


@pytest.mark.parametrize(
    ("numerator", "denominator"),
    [
        (0, 100),
        (1, 0),
        (-1, 100),
        (1, 100001),
        (1001, 1000),
        (True, 100),
        (1, True),
    ],
)
def test_rejects_invalid_scale(numerator, denominator):
    with pytest.raises(MeasurementError):
        measure_length(line(), numerator, denominator)


@pytest.mark.parametrize("unit", ["yard", "km", "", None])
def test_rejects_unsupported_length_unit(unit):
    with pytest.raises(MeasurementError, match="Unsupported"):
        measure_length(line(), 1, 100, unit)


def test_rejects_length_exceeding_supported_limit():
    oversized_line = line(0, 0, 20000, 0)

    with pytest.raises(MeasurementError, match="exceeds supported limits"):
        measure_length(oversized_line, 1, 100000)


def test_rejects_area_exceeding_supported_limit():
    with pytest.raises(MeasurementError, match="exceeds supported limits"):
        measure_rectangle_area(
            rectangle(0, 0, 100000, 100000),
            1,
            100000,
        )


def test_rejects_invalid_zero_length_segment():
    with pytest.raises(MeasurementError, match="drawing-space length"):
        measure_length(line(0, 0, 0, 0), 1, 100)


def test_rejects_invalid_rectangle():
    with pytest.raises(MeasurementError, match="drawing-space area"):
        measure_rectangle_area(rectangle(0, 0, 0, 10), 1, 100)


def test_measurement_record_is_immutable():
    result = measure_length(line(), 1, 100)

    with pytest.raises(AttributeError):
        result.real_world_value = 100


def test_preserves_scale_metadata():
    result = measure_length(line(), 2, 100)

    assert result.scale_numerator == 2
    assert result.scale_denominator == 100
    assert result.drawing_unit == "mm"


def test_area_uses_a_separate_square_millimetre_limit():
    result = measure_rectangle_area(
        rectangle(0, 0, 1000, 1000),
        1,
        1000,
    )

    assert result.real_world_value_base_units == pytest.approx(1_000_000_000_000)
    assert result.base_unit == "mm²"


def test_area_rejects_values_above_square_millimetre_limit():
    with pytest.raises(MeasurementError, match="exceeds supported limits"):
        measure_rectangle_area(
            rectangle(0, 0, 1001, 1001),
            1,
            1000,
        )


def test_length_record_identifies_its_base_unit():
    result = measure_length(line(), 1, 100)

    assert result.base_unit == "mm"
    assert result.real_world_value_base_units == pytest.approx(2000)


def test_rejects_wrong_segment_type():
    with pytest.raises(MeasurementError, match="LineSegment2D"):
        measure_length("not a segment", 1, 100)


def test_rejects_wrong_rectangle_type():
    with pytest.raises(MeasurementError, match="Rectangle2D"):
        measure_rectangle_area("not a rectangle", 1, 100)


def test_invalid_scale_is_rejected_before_native_geometry(monkeypatch):
    import buildsight.geometry.measurement_engine as engine

    def native_must_not_run(_segment):
        raise AssertionError("Native geometry should not be called.")

    monkeypatch.setattr(engine, "segment_length", native_must_not_run)

    with pytest.raises(MeasurementError, match="Scale numerator"):
        engine.measure_length(line(), 0, 100)


def test_native_coordinate_overflow_becomes_measurement_error():
    oversized_coordinate = 10**1000
    oversized_segment = line(0, 0, oversized_coordinate, 0)

    with pytest.raises(MeasurementError, match="drawing-space length"):
        measure_length(oversized_segment, 1, 100)
