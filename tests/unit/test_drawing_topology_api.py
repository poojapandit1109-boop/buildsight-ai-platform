from fastapi.testclient import TestClient

from buildsight.api.app import create_app
from buildsight.api.routes import drawings


def create_client(tmp_path, monkeypatch):
    """Create an API client with an isolated upload directory."""

    monkeypatch.setattr(drawings, "UPLOAD_DIRECTORY", tmp_path)

    return TestClient(create_app())


def line(x1, y1, x2, y2):
    return {
        "geometry_type": "line",
        "x1": x1,
        "y1": y1,
        "x2": x2,
        "y2": y2,
    }


def test_topology_api_single_geometry(tmp_path, monkeypatch):
    client = create_client(tmp_path, monkeypatch)

    response = client.post(
        "/drawings/geometry/topology",
        json={
            "page_number": 1,
            "geometries": [line(0, 0, 10, 0)],
        },
    )

    assert response.status_code == 200
    result = response.json()

    assert result["geometry_count"] == 1
    assert result["group_count"] == 1
    assert result["isolated_geometry_count"] == 1
    assert result["isolated_geometry_indices"] == [0]
    assert result["groups"][0]["geometry_indices"] == [0]


def test_topology_api_connected_lines(tmp_path, monkeypatch):
    client = create_client(tmp_path, monkeypatch)

    response = client.post(
        "/drawings/geometry/topology",
        json={
            "page_number": 1,
            "geometries": [
                line(0, 0, 10, 0),
                line(10, 0, 10, 10),
            ],
        },
    )

    assert response.status_code == 200
    result = response.json()

    assert result["group_count"] == 1
    assert result["isolated_geometry_count"] == 0
    assert result["groups"][0]["geometry_indices"] == [0, 1]


def test_topology_api_disconnected_lines(tmp_path, monkeypatch):
    client = create_client(tmp_path, monkeypatch)

    response = client.post(
        "/drawings/geometry/topology",
        json={
            "page_number": 1,
            "geometries": [
                line(0, 0, 10, 0),
                line(0, 20, 10, 20),
            ],
        },
    )

    assert response.status_code == 200
    result = response.json()

    assert result["group_count"] == 2
    assert result["isolated_geometry_count"] == 2
    assert result["isolated_geometry_indices"] == [0, 1]


def test_topology_api_multiple_groups(tmp_path, monkeypatch):
    client = create_client(tmp_path, monkeypatch)

    response = client.post(
        "/drawings/geometry/topology",
        json={
            "page_number": 2,
            "geometries": [
                line(0, 0, 10, 0),
                line(10, 0, 20, 0),
                line(0, 30, 10, 30),
                line(10, 30, 20, 30),
                line(0, 60, 10, 60),
            ],
        },
    )

    assert response.status_code == 200
    result = response.json()

    assert result["page_number"] == 2
    assert result["geometry_count"] == 5
    assert result["group_count"] == 3
    assert result["isolated_geometry_indices"] == [4]

    groups = [group["geometry_indices"] for group in result["groups"]]

    assert groups == [[0, 1], [2, 3], [4]]


def test_topology_api_endpoint_tolerance(tmp_path, monkeypatch):
    client = create_client(tmp_path, monkeypatch)

    response = client.post(
        "/drawings/geometry/topology",
        json={
            "page_number": 1,
            "endpoint_tolerance": 0.1,
            "geometries": [
                line(0, 0, 10, 0),
                line(10.05, 0, 20, 0),
            ],
        },
    )

    assert response.status_code == 200
    result = response.json()

    assert result["group_count"] == 1
    assert result["groups"][0]["geometry_indices"] == [0, 1]


def test_topology_api_rejects_empty_geometry(tmp_path, monkeypatch):
    client = create_client(tmp_path, monkeypatch)

    response = client.post(
        "/drawings/geometry/topology",
        json={
            "page_number": 1,
            "geometries": [],
        },
    )

    assert response.status_code == 422


def test_topology_api_rejects_invalid_page(tmp_path, monkeypatch):
    client = create_client(tmp_path, monkeypatch)

    response = client.post(
        "/drawings/geometry/topology",
        json={
            "page_number": 0,
            "geometries": [line(0, 0, 10, 0)],
        },
    )

    assert response.status_code == 422


def test_topology_api_rejects_negative_tolerance(tmp_path, monkeypatch):
    client = create_client(tmp_path, monkeypatch)

    response = client.post(
        "/drawings/geometry/topology",
        json={
            "page_number": 1,
            "endpoint_tolerance": -1,
            "geometries": [line(0, 0, 10, 0)],
        },
    )

    assert response.status_code == 422
