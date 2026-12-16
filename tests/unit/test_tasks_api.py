from uuid import UUID

from fastapi.testclient import TestClient

from buildsight.api.app import create_app
from buildsight.api.schemas import TaskCreate

client = TestClient(create_app())


def test_task_submission_returns_accepted_response():
    response = client.post(
        "/tasks",
        json={
            "title": "Analyze residential floor plan",
            "task_type": "drawing_analysis",
            "description": "Extract walls, doors and windows.",
        },
    )

    assert response.status_code == 202

    data = response.json()

    assert UUID(data["task_id"])
    assert data["status"] == "received"
    assert data["title"] == "Analyze residential floor plan"
    assert data["task_type"] == "drawing_analysis"


def test_task_submission_without_optional_description():
    response = client.post(
        "/tasks",
        json={
            "title": "Generate building digital twin",
            "task_type": "digital_twin_generation",
        },
    )

    assert response.status_code == 202
    assert response.json()["status"] == "received"


def test_task_submission_normalizes_title_whitespace():
    response = client.post(
        "/tasks",
        json={
            "title": "  Estimate construction quantities  ",
            "task_type": "quantity_estimation",
        },
    )

    assert response.status_code == 202
    assert response.json()["title"] == "Estimate construction quantities"


def test_task_submission_rejects_title_shorter_than_three_characters():
    response = client.post(
        "/tasks",
        json={
            "title": "AB",
            "task_type": "drawing_analysis",
        },
    )

    assert response.status_code == 422


def test_task_submission_rejects_empty_title():
    response = client.post(
        "/tasks",
        json={
            "title": "   ",
            "task_type": "drawing_analysis",
        },
    )

    assert response.status_code == 422


def test_task_submission_rejects_title_longer_than_120_characters():
    response = client.post(
        "/tasks",
        json={
            "title": "A" * 121,
            "task_type": "drawing_analysis",
        },
    )

    assert response.status_code == 422


def test_task_submission_rejects_invalid_task_type():
    response = client.post(
        "/tasks",
        json={
            "title": "Analyze floor plan",
            "task_type": "unknown_task",
        },
    )

    assert response.status_code == 422


def test_task_submission_rejects_missing_title():
    response = client.post(
        "/tasks",
        json={
            "task_type": "drawing_analysis",
        },
    )

    assert response.status_code == 422


def test_task_submission_rejects_unknown_fields():
    response = client.post(
        "/tasks",
        json={
            "title": "Analyze floor plan",
            "task_type": "drawing_analysis",
            "unexpected_field": "not allowed",
        },
    )

    assert response.status_code == 422


def test_task_submission_rejects_description_longer_than_2000_characters():
    response = client.post(
        "/tasks",
        json={
            "title": "Analyze floor plan",
            "task_type": "drawing_analysis",
            "description": "A" * 2001,
        },
    )

    assert response.status_code == 422


def test_task_create_schema_strips_title_whitespace():
    task = TaskCreate(
        title="  Analyze floor plan  ",
        task_type="drawing_analysis",
    )

    assert task.title == "Analyze floor plan"


def test_task_create_schema_rejects_additional_fields():
    import pytest
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        TaskCreate(
            title="Analyze floor plan",
            task_type="drawing_analysis",
            unexpected_field="not allowed",
        )


def test_openapi_contains_task_submission_endpoint():
    schema = client.app.openapi()

    assert "/tasks" in schema["paths"]
    assert "post" in schema["paths"]["/tasks"]
