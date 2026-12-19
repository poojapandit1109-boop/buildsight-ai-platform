import pytest
from pydantic import ValidationError

from buildsight.ingestion.drawing_measurement import (
    DrawingMeasurementError,
    calculate_drawing_measurement,
)
from buildsight.ingestion.schemas import DrawingMeasurementRequest


def test_calculates_metric_measurement_at_scale_1_to_100() -> None:
    request = DrawingMeasurementRequest(
        paper_value=20,
        paper_unit="mm",
        scale_numerator=1,
        scale_denominator=100,
        output_unit="mm",
    )

    result = calculate_drawing_measurement(request)

    assert result.real_world_value == pytest.approx(2000)
    assert result.real_world_value_mm == pytest.approx(2000)
    assert result.output_unit == "mm"


def test_converts_centimetres_to_metres() -> None:
    request = DrawingMeasurementRequest(
        paper_value=2,
        paper_unit="cm",
        scale_numerator=1,
        scale_denominator=50,
        output_unit="m",
    )

    result = calculate_drawing_measurement(request)

    assert result.real_world_value == pytest.approx(1)
    assert result.real_world_value_mm == pytest.approx(1000)


def test_converts_inches_to_millimetres() -> None:
    request = DrawingMeasurementRequest(
        paper_value=1,
        paper_unit="in",
        scale_numerator=1,
        scale_denominator=100,
        output_unit="mm",
    )

    result = calculate_drawing_measurement(request)

    assert result.real_world_value == pytest.approx(2540)
    assert result.real_world_value_mm == pytest.approx(2540)


def test_converts_millimetres_to_feet() -> None:
    request = DrawingMeasurementRequest(
        paper_value=10,
        paper_unit="mm",
        scale_numerator=1,
        scale_denominator=100,
        output_unit="ft",
    )

    result = calculate_drawing_measurement(request)

    assert result.real_world_value == pytest.approx(1000 / 304.8)
    assert result.real_world_value_mm == pytest.approx(1000)


def test_converts_centimetres_to_inches() -> None:
    request = DrawingMeasurementRequest(
        paper_value=1,
        paper_unit="cm",
        scale_numerator=1,
        scale_denominator=10,
        output_unit="in",
    )

    result = calculate_drawing_measurement(request)

    assert result.real_world_value == pytest.approx(100 / 25.4)


def test_supports_non_unit_scale_numerator() -> None:
    request = DrawingMeasurementRequest(
        paper_value=10,
        paper_unit="mm",
        scale_numerator=2,
        scale_denominator=100,
        output_unit="mm",
    )

    result = calculate_drawing_measurement(request)

    assert result.real_world_value_mm == pytest.approx(500)


def test_rejects_measurement_exceeding_supported_real_world_limit() -> None:
    request = DrawingMeasurementRequest(
        paper_value=1_000_000,
        paper_unit="mm",
        scale_numerator=1,
        scale_denominator=100000,
        output_unit="mm",
    )

    with pytest.raises(
        DrawingMeasurementError,
        match="exceeds supported limits",
    ):
        calculate_drawing_measurement(request)


@pytest.mark.parametrize(
    "overrides",
    [
        {"paper_value": 0},
        {"paper_value": -1},
        {"paper_value": 1_000_001},
        {"scale_numerator": 0},
        {"scale_numerator": 1001},
        {"scale_denominator": 0},
        {"scale_denominator": 100001},
        {"paper_unit": "m"},
        {"output_unit": "yard"},
    ],
)
def test_rejects_invalid_measurement_request(
    overrides: dict[str, object],
) -> None:
    values: dict[str, object] = {
        "paper_value": 20,
        "paper_unit": "mm",
        "scale_numerator": 1,
        "scale_denominator": 100,
        "output_unit": "mm",
    }
    values.update(overrides)

    with pytest.raises(ValidationError):
        DrawingMeasurementRequest(**values)


def test_rejects_unexpected_request_fields() -> None:
    with pytest.raises(ValidationError):
        DrawingMeasurementRequest(
            paper_value=20,
            paper_unit="mm",
            scale_numerator=1,
            scale_denominator=100,
            output_unit="mm",
            unexpected_field=True,
        )
