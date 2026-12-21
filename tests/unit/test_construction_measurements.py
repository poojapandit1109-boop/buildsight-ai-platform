import pytest
from pydantic import ValidationError

from buildsight.geometry.construction_elements import (
    ConstructionElement,
    ConstructionElementCollection,
    ConstructionElementType,
    ConstructionGeometryType,
)
from buildsight.geometry.construction_measurements import (
    ConstructionMeasurementError,
    measure_construction_elements,
)
from buildsight.geometry.measurement_engine import MeasurementType
from buildsight.ingestion.schemas import (
    DrawingGeometryExtractionResponse,
    DrawingGeometryPrimitive,
)


def make_element(
    element_type=ConstructionElementType.WALL,
    geometry_type=ConstructionGeometryType.LINE,
    geometry_index=0,
    name="Test element",
    **kwargs,
):
    return ConstructionElement(
        element_type=element_type,
        name=name,
        page_number=1,
        geometry_index=geometry_index,
        geometry_type=geometry_type,
        **kwargs,
    )


def make_collection(*elements):
    return ConstructionElementCollection(
        page_number=1,
        elements=elements,
    )


def make_line(x1=0, y1=0, x2=3, y2=4):
    return DrawingGeometryPrimitive(
        geometry_type="line",
        x1=x1,
        y1=y1,
        x2=x2,
        y2=y2,
    )


def make_rectangle(x1=0, y1=0, x2=10, y2=20):
    return DrawingGeometryPrimitive(
        geometry_type="rectangle",
        x1=x1,
        y1=y1,
        x2=x2,
        y2=y2,
    )


def make_extraction(*geometries, page_number=1, geometry_count=None):
    return DrawingGeometryExtractionResponse(
        page_number=page_number,
        geometries=list(geometries),
        geometry_count=(len(geometries) if geometry_count is None else geometry_count),
    )


def test_measures_line_in_drawing_units_without_assuming_scale():
    element = make_element()
    result = measure_construction_elements(
        make_collection(element),
        make_extraction(make_line()),
    )

    measurement = result.measurements[0].drawing_measurements[0]

    assert result.page_number == 1
    assert result.element_count == 1
    assert result.geometry_count == 1
    assert result.scale_applied is False
    assert measurement.measurement_type == MeasurementType.LENGTH
    assert measurement.drawing_value == pytest.approx(5)
    assert measurement.drawing_unit == "drawing_units"
    assert result.measurements[0].scaled_measurements == ()


def test_measures_rectangle_area_and_perimeter_in_drawing_units():
    element = make_element(
        element_type=ConstructionElementType.FLOOR,
        geometry_type=ConstructionGeometryType.RECTANGLE,
    )
    result = measure_construction_elements(
        make_collection(element),
        make_extraction(make_rectangle()),
    )

    measurements = result.measurements[0].drawing_measurements

    assert [item.measurement_type for item in measurements] == [
        MeasurementType.AREA,
        MeasurementType.PERIMETER,
    ]
    assert measurements[0].drawing_value == pytest.approx(200)
    assert measurements[1].drawing_value == pytest.approx(60)
    assert all(item.drawing_unit == "drawing_units" for item in measurements)


def test_preserves_element_identity_and_geometry_reference():
    element = make_element()
    result = measure_construction_elements(
        make_collection(element),
        make_extraction(make_line()),
    )

    measurement = result.measurements[0]

    assert measurement.element_id == str(element.element_id)
    assert measurement.element_type == ConstructionElementType.WALL
    assert measurement.page_number == 1
    assert measurement.geometry_index == 0


def test_measures_line_with_explicit_scale():
    element = make_element()
    result = measure_construction_elements(
        make_collection(element),
        make_extraction(make_line()),
        scale_numerator=1,
        scale_denominator=100,
    )

    measurement = result.measurements[0]

    assert result.scale_applied is True
    assert len(measurement.scaled_measurements) == 1
    assert measurement.scaled_measurements[0].measurement_type == MeasurementType.LENGTH
    assert measurement.scaled_measurements[0].drawing_value == pytest.approx(5)
    assert measurement.scaled_measurements[0].real_world_value == pytest.approx(0.5)
    assert measurement.scaled_measurements[0].output_unit == "m"


def test_measures_rectangle_with_explicit_scale():
    element = make_element(
        element_type=ConstructionElementType.SLAB,
        geometry_type=ConstructionGeometryType.RECTANGLE,
    )
    result = measure_construction_elements(
        make_collection(element),
        make_extraction(make_rectangle()),
        scale_numerator=1,
        scale_denominator=100,
    )

    measurements = result.measurements[0].scaled_measurements

    assert len(measurements) == 2
    assert measurements[0].measurement_type == MeasurementType.AREA
    assert measurements[0].real_world_value == pytest.approx(2)
    assert measurements[0].output_unit == "m²"
    assert measurements[1].measurement_type == MeasurementType.PERIMETER
    assert measurements[1].real_world_value == pytest.approx(6)
    assert measurements[1].output_unit == "m"


def test_supports_explicit_output_unit():
    element = make_element()
    result = measure_construction_elements(
        make_collection(element),
        make_extraction(make_line()),
        scale_numerator=1,
        scale_denominator=100,
        output_unit="ft",
    )

    assert result.measurements[0].scaled_measurements[0].output_unit == "ft"


@pytest.mark.parametrize(
    ("numerator", "denominator"),
    [
        (1, None),
        (None, 100),
    ],
)
def test_rejects_incomplete_scale(numerator, denominator):
    with pytest.raises(ConstructionMeasurementError, match="supplied together"):
        measure_construction_elements(
            make_collection(make_element()),
            make_extraction(make_line()),
            scale_numerator=numerator,
            scale_denominator=denominator,
        )


@pytest.mark.parametrize(
    ("numerator", "denominator"),
    [
        (0, 100),
        (1, 0),
        (True, 100),
        (1, True),
    ],
)
def test_rejects_invalid_scale(numerator, denominator):
    with pytest.raises(ConstructionMeasurementError):
        measure_construction_elements(
            make_collection(make_element()),
            make_extraction(make_line()),
            scale_numerator=numerator,
            scale_denominator=denominator,
        )


def test_rejects_unsupported_output_unit_when_scale_is_used():
    with pytest.raises(ConstructionMeasurementError):
        measure_construction_elements(
            make_collection(make_element()),
            make_extraction(make_line()),
            scale_numerator=1,
            scale_denominator=100,
            output_unit="yard",
        )


def test_rejects_page_mismatch():
    with pytest.raises(ConstructionMeasurementError, match="same drawing page"):
        measure_construction_elements(
            make_collection(make_element()),
            make_extraction(make_line(), page_number=2),
        )


def test_rejects_missing_geometry_index():
    element = make_element(geometry_index=1)

    with pytest.raises(ConstructionMeasurementError, match="does not exist"):
        measure_construction_elements(
            make_collection(element),
            make_extraction(make_line()),
        )


def test_rejects_geometry_type_mismatch():
    element = make_element(geometry_type=ConstructionGeometryType.RECTANGLE)

    with pytest.raises(ConstructionMeasurementError, match="Geometry type mismatch"):
        measure_construction_elements(
            make_collection(element),
            make_extraction(make_line()),
        )


def test_rejects_inconsistent_extraction_geometry_count():
    with pytest.raises(ConstructionMeasurementError, match="geometry_count"):
        measure_construction_elements(
            make_collection(make_element()),
            make_extraction(make_line(), geometry_count=2),
        )


def test_supports_multiple_elements_referencing_same_primitive():
    first = make_element(name="Wall one")
    second = make_element(name="Wall two")

    result = measure_construction_elements(
        make_collection(first, second),
        make_extraction(make_line()),
    )

    assert result.element_count == 2
    assert result.measurements[0].geometry_index == 0
    assert result.measurements[1].geometry_index == 0


def test_supports_multiple_geometry_indices():
    first = make_element(geometry_index=0)
    second = make_element(geometry_index=1)

    result = measure_construction_elements(
        make_collection(first, second),
        make_extraction(make_line(), make_line(0, 0, 6, 8)),
    )

    assert result.measurements[0].drawing_measurements[0].drawing_value == pytest.approx(5)
    assert result.measurements[1].drawing_measurements[0].drawing_value == pytest.approx(10)


def test_rectangle_measurements_keep_drawing_and_scaled_values_separate():
    element = make_element(
        element_type=ConstructionElementType.OPENING,
        geometry_type=ConstructionGeometryType.RECTANGLE,
        width_mm=1000,
        height_mm=2000,
    )

    result = measure_construction_elements(
        make_collection(element),
        make_extraction(make_rectangle()),
        scale_numerator=1,
        scale_denominator=100,
    )

    measurement = result.measurements[0]

    assert measurement.drawing_measurements[0].drawing_value == pytest.approx(200)
    assert measurement.scaled_measurements[0].real_world_value == pytest.approx(2)
    assert measurement.drawing_measurements[0].drawing_unit == "drawing_units"


def test_result_models_are_immutable():
    result = measure_construction_elements(
        make_collection(make_element()),
        make_extraction(make_line()),
    )

    with pytest.raises(ValidationError):
        result.page_number = 2

    with pytest.raises(ValidationError):
        result.measurements[0].geometry_index = 4


def test_result_supports_json_round_trip():
    result = measure_construction_elements(
        make_collection(make_element()),
        make_extraction(make_line()),
    )

    restored = type(result).model_validate_json(result.model_dump_json())

    assert restored == result


def test_scaled_result_supports_json_round_trip():
    result = measure_construction_elements(
        make_collection(make_element()),
        make_extraction(make_line()),
        scale_numerator=1,
        scale_denominator=100,
    )

    restored = type(result).model_validate_json(result.model_dump_json())

    assert restored == result


def test_rejects_wrong_collection_type():
    with pytest.raises(ConstructionMeasurementError, match="collection"):
        measure_construction_elements(
            "not a collection",
            make_extraction(make_line()),
        )


def test_rejects_wrong_extraction_type():
    with pytest.raises(ConstructionMeasurementError, match="extraction"):
        measure_construction_elements(
            make_collection(make_element()),
            "not an extraction",
        )
