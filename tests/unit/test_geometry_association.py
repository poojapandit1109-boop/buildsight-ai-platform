from uuid import uuid4

import pytest
from pydantic import ValidationError

from buildsight.geometry import (
    ConstructionElement,
    ConstructionElementCollection,
    ConstructionElementType,
    ConstructionGeometryType,
    GeometryAssociationError,
    GeometryAssociationResult,
    associate_construction_elements,
)
from buildsight.ingestion.schemas import (
    DrawingGeometryExtractionResponse,
    DrawingGeometryPrimitive,
)


def make_primitive(geometry_type="line", **overrides):
    values = {
        "geometry_type": geometry_type,
        "x1": 0,
        "y1": 0,
        "x2": 100,
        "y2": 0,
    }

    if geometry_type == "rectangle":
        values.update({"x2": 100, "y2": 50})

    values.update(overrides)
    return DrawingGeometryPrimitive(**values)


def make_element(
    geometry_index=0,
    geometry_type=ConstructionGeometryType.LINE,
    element_type=ConstructionElementType.WALL,
):
    extra = (
        {"width_mm": 900, "height_mm": 2100}
        if element_type == ConstructionElementType.OPENING
        else {}
    )

    return ConstructionElement(
        element_type=element_type,
        name="Test element",
        page_number=1,
        geometry_index=geometry_index,
        geometry_type=geometry_type,
        **extra,
    )


def make_collection(*elements):
    return ConstructionElementCollection(
        page_number=1,
        elements=elements or (make_element(),),
    )


def make_extraction(*geometries, page_number=1):
    return DrawingGeometryExtractionResponse(
        page_number=page_number,
        geometries=geometries or (make_primitive(),),
        geometry_count=len(geometries) if geometries else 1,
    )


def test_associates_element_with_existing_line_geometry():
    element = make_element()
    collection = make_collection(element)
    extraction = make_extraction(make_primitive())

    result = associate_construction_elements(collection, extraction)

    assert isinstance(result, GeometryAssociationResult)
    assert result.page_number == 1
    assert result.geometry_count == 1
    assert len(result.associations) == 1
    assert result.associations[0].element_id == element.element_id
    assert result.associations[0].geometry_index == 0
    assert result.associations[0].geometry_type == ConstructionGeometryType.LINE


def test_associates_element_with_rectangle_geometry():
    element = make_element(
        geometry_type=ConstructionGeometryType.RECTANGLE,
    )
    extraction = make_extraction(make_primitive("rectangle"))

    result = associate_construction_elements(
        make_collection(element),
        extraction,
    )

    assert result.associations[0].geometry_type == ConstructionGeometryType.RECTANGLE


def test_associates_multiple_elements_with_different_indices():
    first = make_element(geometry_index=0)

    extraction = make_extraction(
        make_primitive("line"),
        make_primitive("rectangle"),
    )

    # The second element must be compatible with rectangle geometry.
    second = make_element(
        geometry_index=1,
        geometry_type=ConstructionGeometryType.RECTANGLE,
    )

    result = associate_construction_elements(
        make_collection(first, second),
        extraction,
    )

    assert [item.geometry_index for item in result.associations] == [0, 1]


def test_allows_multiple_elements_to_reference_same_geometry():
    first = make_element()
    second = make_element()

    result = associate_construction_elements(
        make_collection(first, second),
        make_extraction(make_primitive()),
    )

    assert len(result.associations) == 2
    assert result.associations[0].geometry_index == 0
    assert result.associations[1].geometry_index == 0


def test_rejects_geometry_index_outside_extraction():
    element = make_element(geometry_index=1)

    with pytest.raises(GeometryAssociationError, match="does not exist"):
        associate_construction_elements(
            make_collection(element),
            make_extraction(make_primitive()),
        )


def test_rejects_empty_extraction_geometry():
    element = make_element()

    extraction = DrawingGeometryExtractionResponse(
        page_number=1,
        geometries=[],
        geometry_count=0,
    )

    with pytest.raises(GeometryAssociationError, match="does not exist"):
        associate_construction_elements(
            make_collection(element),
            extraction,
        )


def test_rejects_geometry_type_mismatch():
    element = make_element(
        geometry_type=ConstructionGeometryType.RECTANGLE,
    )

    with pytest.raises(GeometryAssociationError, match="Geometry type mismatch"):
        associate_construction_elements(
            make_collection(element),
            make_extraction(make_primitive("line")),
        )


def test_rejects_page_number_mismatch():
    element = make_element()

    extraction = make_extraction(
        make_primitive(),
        page_number=2,
    )

    with pytest.raises(GeometryAssociationError, match="same drawing page"):
        associate_construction_elements(
            make_collection(element),
            extraction,
        )


def test_rejects_extraction_geometry_count_mismatch():
    element = make_element()

    extraction = DrawingGeometryExtractionResponse(
        page_number=1,
        geometries=[make_primitive()],
        geometry_count=2,
    )

    with pytest.raises(GeometryAssociationError, match="geometry_count"):
        associate_construction_elements(
            make_collection(element),
            extraction,
        )


def test_reports_actual_extraction_geometry_count():
    element = make_element(geometry_index=1)

    extraction = make_extraction(
        make_primitive(),
        make_primitive(),
    )

    result = associate_construction_elements(
        make_collection(element),
        extraction,
    )

    assert result.geometry_count == 2


def test_rejects_invalid_collection_argument():
    with pytest.raises(GeometryAssociationError, match="ConstructionElementCollection"):
        associate_construction_elements(
            object(),
            make_extraction(make_primitive()),
        )


def test_rejects_invalid_extraction_argument():
    with pytest.raises(GeometryAssociationError, match="DrawingGeometryExtractionResponse"):
        associate_construction_elements(
            make_collection(),
            object(),
        )


def test_association_result_is_immutable():
    result = associate_construction_elements(
        make_collection(),
        make_extraction(make_primitive()),
    )

    with pytest.raises(ValidationError, match="frozen"):
        result.page_number = 2


def test_association_record_preserves_element_identity():
    element_id = uuid4()

    element = make_element()
    element = element.model_copy(update={"element_id": element_id})

    result = associate_construction_elements(
        make_collection(element),
        make_extraction(make_primitive()),
    )

    assert result.associations[0].element_id == element_id
