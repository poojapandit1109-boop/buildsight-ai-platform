"""Tests for immutable, versioned digital twin snapshots."""

from uuid import uuid4

import pytest
from pydantic import ValidationError

from buildsight.digital_twin import (
    BuildingSpatialBounds,
    DigitalTwinSnapshot,
    SpatialFindingCode,
    SpatialFindingSeverity,
    SpatialValidationFinding,
    create_digital_twin_snapshot,
    validate_building_spatial,
)
from buildsight.estimation import (
    MaterialCostRule,
    MaterialQuantityRule,
    run_estimation_pipeline,
)
from buildsight.geometry import (
    BuildingElement3D,
    BuildingModel3D,
    ConstructionElementType,
    Geometry3DUnit,
    Mesh3D,
    Point3D,
)


@pytest.fixture
def model():
    vertices = (
        Point3D(x=0, y=0, z=0),
        Point3D(x=1, y=0, z=0),
        Point3D(x=0, y=1, z=0),
        Point3D(x=0, y=0, z=1),
    )

    faces = (
        (0, 2, 1),
        (0, 1, 3),
        (0, 3, 2),
        (1, 2, 3),
    )

    element = BuildingElement3D(
        source_element_id=uuid4(),
        element_type=ConstructionElementType.WALL,
        name="External wall",
        level="Level 1",
        material="Concrete",
        mesh=Mesh3D(vertices=vertices, faces=faces),
    )

    return BuildingModel3D(
        name="Snapshot Test Building",
        unit=Geometry3DUnit.MILLIMETRES,
        elements=(element,),
    )


@pytest.fixture
def spatial_report(model):
    bounds = BuildingSpatialBounds(
        minimum=Point3D(x=-1, y=-1, z=-1),
        maximum=Point3D(x=2, y=2, z=2),
    )

    return validate_building_spatial(model, bounds)


@pytest.fixture
def estimation_report(model):
    element_id = model.elements[0].element_id

    material_rules = (
        MaterialQuantityRule(
            material_name="Wall coating",
            target_element_ids=(element_id,),
            basis="area",
            consumption_rate=2.5,
            material_unit="kg",
            basis_unit="mm²",
            application_factor=2.0,
        ),
    )

    price_rules = (
        MaterialCostRule(
            material_name="Wall coating",
            material_unit="kg",
            unit_price=12.0,
            currency="INR",
        ),
    )

    return run_estimation_pipeline(
        model,
        material_rules,
        price_rules,
    )


@pytest.fixture
def snapshot(model, spatial_report):
    return create_digital_twin_snapshot(model, spatial_report)


def test_creates_valid_snapshot(snapshot, model, spatial_report):
    assert isinstance(snapshot, DigitalTwinSnapshot)
    assert snapshot.building_model.model_id == model.model_id
    assert snapshot.spatial_validation_report is spatial_report
    assert snapshot.version == 1
    assert snapshot.estimation_report is None


def test_generates_unique_snapshot_ids(model, spatial_report):
    first = create_digital_twin_snapshot(model, spatial_report)
    second = create_digital_twin_snapshot(model, spatial_report)

    assert first.snapshot_id != second.snapshot_id


def test_accepts_explicit_snapshot_version(model, spatial_report):
    result = create_digital_twin_snapshot(
        model,
        spatial_report,
        version=7,
    )

    assert result.version == 7


def test_includes_optional_estimation_report(
    model,
    spatial_report,
    estimation_report,
):
    result = create_digital_twin_snapshot(
        model,
        spatial_report,
        estimation_report,
    )

    assert result.estimation_report is estimation_report
    assert result.estimation_report.quantity_report.model_id == model.model_id


def test_rejects_wrong_building_model_type(spatial_report):
    with pytest.raises(TypeError, match="BuildingModel3D"):
        create_digital_twin_snapshot({}, spatial_report)


def test_rejects_wrong_spatial_report_type(model):
    with pytest.raises(TypeError, match="BuildingSpatialValidationReport"):
        create_digital_twin_snapshot(model, {})


def test_rejects_wrong_estimation_report_type(model, spatial_report):
    with pytest.raises(TypeError, match="EstimationPipelineReport"):
        create_digital_twin_snapshot(model, spatial_report, {})


def test_rejects_spatial_model_id_mismatch(model, spatial_report):
    wrong_report = spatial_report.model_copy(update={"model_id": uuid4()})

    with pytest.raises(ValidationError, match="model_id"):
        create_digital_twin_snapshot(model, wrong_report)


def test_rejects_spatial_unit_mismatch(model, spatial_report):
    wrong_report = spatial_report.model_copy(update={"unit": Geometry3DUnit.METRES})

    with pytest.raises(ValidationError, match="unit"):
        create_digital_twin_snapshot(model, wrong_report)


def test_rejects_missing_spatial_element_bounds(model, spatial_report):
    wrong_report = spatial_report.model_copy(update={"element_bounds": ()})

    with pytest.raises(ValidationError, match="exactly"):
        create_digital_twin_snapshot(model, wrong_report)


def test_rejects_spatial_element_name_mismatch(model, spatial_report):
    extent = spatial_report.element_bounds[0].model_copy(update={"element_name": "Different wall"})
    wrong_report = spatial_report.model_copy(update={"element_bounds": (extent,)})

    with pytest.raises(ValidationError, match="names"):
        create_digital_twin_snapshot(model, wrong_report)


def test_rejects_stale_spatial_geometry_bounds(model, spatial_report):
    extent = spatial_report.element_bounds[0].model_copy(
        update={
            "maximum": Point3D(x=3, y=3, z=3),
        }
    )
    wrong_report = spatial_report.model_copy(update={"element_bounds": (extent,)})

    with pytest.raises(ValidationError, match="geometry"):
        create_digital_twin_snapshot(model, wrong_report)


def test_rejects_findings_with_unknown_element_ids(model, spatial_report):
    finding = SpatialValidationFinding(
        code=SpatialFindingCode.ELEMENT_OUT_OF_BOUNDS,
        severity=SpatialFindingSeverity.ERROR,
        message="Unknown element finding.",
        element_ids=(uuid4(),),
    )
    wrong_report = spatial_report.model_copy(update={"findings": (finding,)})

    with pytest.raises(ValidationError, match="findings"):
        create_digital_twin_snapshot(model, wrong_report)


def test_rejects_estimation_model_id_mismatch(
    model,
    spatial_report,
    estimation_report,
):
    wrong_model_id = uuid4()

    quantity = estimation_report.quantity_report.model_copy(update={"model_id": wrong_model_id})
    material = estimation_report.material_report.model_copy(update={"model_id": wrong_model_id})
    cost = estimation_report.cost_report.model_copy(update={"model_id": wrong_model_id})

    wrong_estimation = estimation_report.model_copy(
        update={
            "quantity_report": quantity,
            "material_report": material,
            "cost_report": cost,
        }
    )

    with pytest.raises(ValidationError, match="model_id"):
        create_digital_twin_snapshot(
            model,
            spatial_report,
            wrong_estimation,
        )


def test_rejects_estimation_building_name_mismatch(
    model,
    spatial_report,
    estimation_report,
):
    quantity = estimation_report.quantity_report.model_copy(
        update={"building_name": "Different building"}
    )
    wrong_estimation = estimation_report.model_copy(update={"quantity_report": quantity})

    with pytest.raises(ValidationError, match="building name"):
        create_digital_twin_snapshot(
            model,
            spatial_report,
            wrong_estimation,
        )


def test_rejects_estimation_unit_mismatch(
    model,
    spatial_report,
    estimation_report,
):
    quantity = estimation_report.quantity_report.model_copy(update={"unit": Geometry3DUnit.METRES})
    wrong_estimation = estimation_report.model_copy(update={"quantity_report": quantity})

    with pytest.raises(ValidationError, match="unit"):
        create_digital_twin_snapshot(
            model,
            spatial_report,
            wrong_estimation,
        )


def test_rejects_missing_estimation_element(
    model,
    spatial_report,
    estimation_report,
):
    quantity = estimation_report.quantity_report.model_copy(update={"element_quantities": ()})
    wrong_estimation = estimation_report.model_copy(update={"quantity_report": quantity})

    with pytest.raises(ValidationError, match="unknown element IDs"):
        create_digital_twin_snapshot(
            model,
            spatial_report,
            wrong_estimation,
        )


def test_rejects_estimation_element_name_mismatch(
    model,
    spatial_report,
    estimation_report,
):
    item = estimation_report.quantity_report.element_quantities[0].model_copy(
        update={"element_name": "Different wall"}
    )
    quantity = estimation_report.quantity_report.model_copy(update={"element_quantities": (item,)})
    wrong_estimation = estimation_report.model_copy(update={"quantity_report": quantity})

    with pytest.raises(ValidationError, match="element names"):
        create_digital_twin_snapshot(
            model,
            spatial_report,
            wrong_estimation,
        )


@pytest.mark.parametrize("version", [0, -1, 1_000_000_001, True])
def test_rejects_invalid_snapshot_versions(model, spatial_report, version):
    with pytest.raises(ValidationError):
        create_digital_twin_snapshot(
            model,
            spatial_report,
            version=version,
        )


def test_snapshot_is_immutable(snapshot):
    with pytest.raises(ValidationError):
        snapshot.version = 2


def test_snapshot_rejects_extra_fields(model, spatial_report):
    with pytest.raises(ValidationError, match="Extra inputs"):
        DigitalTwinSnapshot(
            version=1,
            building_model=model,
            spatial_validation_report=spatial_report,
            unexpected=True,
        )


def test_snapshot_json_round_trip(snapshot):
    restored = DigitalTwinSnapshot.model_validate_json(snapshot.model_dump_json())

    assert restored == snapshot
    assert restored.snapshot_id == snapshot.snapshot_id
    assert restored.building_model.model_id == snapshot.building_model.model_id


def test_snapshot_creation_does_not_mutate_source_models(
    model,
    spatial_report,
    estimation_report,
):
    original_model_id = model.model_id
    original_element = model.elements[0]
    original_bounds = spatial_report.element_bounds[0]

    create_digital_twin_snapshot(
        model,
        spatial_report,
        estimation_report,
    )

    assert model.model_id == original_model_id
    assert model.elements[0] == original_element
    assert spatial_report.element_bounds[0] == original_bounds
