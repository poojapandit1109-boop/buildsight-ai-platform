from fastapi.testclient import TestClient

from buildsight.api.app import create_app


def create_client():
    return TestClient(create_app())


def line(x1, y1, x2, y2):
    return {
        "geometry_type": "line",
        "x1": x1,
        "y1": y1,
        "x2": x2,
        "y2": y2,
    }


def rectangle(x1, y1, x2, y2):
    return {
        "geometry_type": "rectangle",
        "x1": x1,
        "y1": y1,
        "x2": x2,
        "y2": y2,
    }


def test_region_api_detects_rectangle():
    client = create_client()

    response = client.post(
        "/drawings/geometry/regions",
        json={
            "page_number": 1,
            "geometries": [rectangle(0, 0, 10, 10)],
        },
    )

    assert response.status_code == 200

    result = response.json()

    assert result["page_number"] == 1
    assert result["geometry_count"] == 1
    assert result["region_count"] == 1

    region = result["regions"][0]

    assert region["region_id"] == 0
    assert region["geometry_indices"] == [0]
    assert region["area"] == 100
    assert region["perimeter"] == 40
    assert len(region["vertices"]) == 4


def test_region_api_detects_four_connected_lines():
    client = create_client()

    response = client.post(
        "/drawings/geometry/regions",
        json={
            "page_number": 1,
            "geometries": [
                line(0, 0, 10, 0),
                line(10, 0, 10, 10),
                line(10, 10, 0, 10),
                line(0, 10, 0, 0),
            ],
        },
    )

    assert response.status_code == 200

    result = response.json()

    assert result["region_count"] == 1
    assert result["regions"][0]["geometry_indices"] == [0, 1, 2, 3]


def test_region_api_does_not_detect_open_chain():
    client = create_client()

    response = client.post(
        "/drawings/geometry/regions",
        json={
            "page_number": 1,
            "geometries": [
                line(0, 0, 10, 0),
                line(10, 0, 20, 0),
                line(20, 0, 20, 10),
            ],
        },
    )

    assert response.status_code == 200

    result = response.json()

    assert result["geometry_count"] == 3
    assert result["region_count"] == 0
    assert result["regions"] == []


def test_region_api_detects_four_faces_from_crossing_diagonals():
    client = create_client()

    response = client.post(
        "/drawings/geometry/regions",
        json={
            "page_number": 1,
            "geometries": [
                rectangle(0, 0, 10, 10),
                line(0, 0, 10, 10),
                line(10, 0, 0, 10),
            ],
        },
    )

    assert response.status_code == 200

    result = response.json()

    assert result["region_count"] == 4

    areas = sorted(
        region["area"]
        for region in result["regions"]
    )

    assert areas == [25, 25, 25, 25]


def test_region_api_rejects_empty_geometry():
    client = create_client()

    response = client.post(
        "/drawings/geometry/regions",
        json={
            "page_number": 1,
            "geometries": [],
        },
    )

    assert response.status_code == 422


def test_region_api_rejects_invalid_page():
    client = create_client()

    response = client.post(
        "/drawings/geometry/regions",
        json={
            "page_number": 0,
            "geometries": [rectangle(0, 0, 10, 10)],
        },
    )

    assert response.status_code == 422


def test_region_api_rejects_negative_tolerance():
    client = create_client()

    response = client.post(
        "/drawings/geometry/regions",
        json={
            "page_number": 1,
            "endpoint_tolerance": -1,
            "geometries": [rectangle(0, 0, 10, 10)],
        },
    )

    assert response.status_code == 422
