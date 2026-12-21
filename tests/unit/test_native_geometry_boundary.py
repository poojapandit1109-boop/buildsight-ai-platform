import ctypes
from types import SimpleNamespace

import pytest

from buildsight import native_geometry


def test_get_library_rejects_missing_dll(monkeypatch, tmp_path):
    missing_dll = tmp_path / "missing_geometry.dll"

    monkeypatch.setattr(
        native_geometry,
        "_DEFAULT_LIBRARY_PATH",
        missing_dll,
    )
    monkeypatch.setattr(native_geometry, "_library", None)

    with pytest.raises(RuntimeError):
        native_geometry._get_library()


def test_get_library_wraps_native_loader_error(
    monkeypatch,
    tmp_path,
):
    fake_dll = tmp_path / "fake_geometry.dll"
    fake_dll.write_bytes(b"not a real DLL")

    monkeypatch.setattr(
        native_geometry,
        "_DEFAULT_LIBRARY_PATH",
        fake_dll,
    )
    monkeypatch.setattr(native_geometry, "_library", None)
    monkeypatch.setattr(
        native_geometry,
        "_dll_directory_handle",
        None,
    )

    monkeypatch.setattr(
        native_geometry.os,
        "add_dll_directory",
        lambda *args, **kwargs: object(),
        raising=False,
    )

    def simulated_loader_failure(*args, **kwargs):
        raise OSError("simulated native loader failure")

    monkeypatch.setattr(
        native_geometry.ctypes,
        "CDLL",
        simulated_loader_failure,
    )

    with pytest.raises(RuntimeError, match="Unable to load"):
        native_geometry._get_library()


def test_configure_library_sets_all_ctypes_signatures():
    ng = native_geometry

    function_names = [
        "bs_geometry_distance",
        "bs_line_segment_length",
        "bs_rectangle_area",
        "bs_rectangle_perimeter",
        "bs_geometry_distance_batch",
        "bs_line_segment_length_batch",
        "bs_rectangle_area_batch",
        "bs_rectangle_perimeter_batch",
        "bs_collection_bounds",
        "bs_point_in_rectangle",
        "bs_rectangles_intersect",
        "bs_point_in_rectangle_batch",
        "bs_spatial_index_create",
        "bs_spatial_index_destroy",
        "bs_spatial_index_insert",
        "bs_spatial_index_query_candidates",
        "bs_spatial_index_query_intersections",
        "bs_spatial_index_clear",
        "bs_spatial_index_size",
    ]

    fake_library = SimpleNamespace()

    for name in function_names:
        setattr(fake_library, name, lambda *args: 0)

    point_pointer = ctypes.POINTER(ng._BSPoint2D)
    segment_pointer = ctypes.POINTER(ng._BSLineSegment2D)
    rectangle_pointer = ctypes.POINTER(ng._BSRectangle2D)
    double_pointer = ctypes.POINTER(ctypes.c_double)
    int_pointer = ctypes.POINTER(ctypes.c_int)
    size_pointer = ctypes.POINTER(ctypes.c_size_t)
    spatial_index_pointer = ng._BSSpatialIndexPointer

    expected_signatures = {
        "bs_geometry_distance": [
            point_pointer,
            point_pointer,
            double_pointer,
        ],
        "bs_line_segment_length": [
            segment_pointer,
            double_pointer,
        ],
        "bs_rectangle_area": [
            rectangle_pointer,
            double_pointer,
        ],
        "bs_rectangle_perimeter": [
            rectangle_pointer,
            double_pointer,
        ],
        "bs_geometry_distance_batch": [
            point_pointer,
            point_pointer,
            double_pointer,
            ctypes.c_size_t,
        ],
        "bs_line_segment_length_batch": [
            segment_pointer,
            double_pointer,
            ctypes.c_size_t,
        ],
        "bs_rectangle_area_batch": [
            rectangle_pointer,
            double_pointer,
            ctypes.c_size_t,
        ],
        "bs_rectangle_perimeter_batch": [
            rectangle_pointer,
            double_pointer,
            ctypes.c_size_t,
        ],
        "bs_collection_bounds": [
            rectangle_pointer,
            ctypes.c_size_t,
            rectangle_pointer,
        ],
        "bs_point_in_rectangle": [
            point_pointer,
            rectangle_pointer,
            int_pointer,
        ],
        "bs_rectangles_intersect": [
            rectangle_pointer,
            rectangle_pointer,
            int_pointer,
        ],
        "bs_point_in_rectangle_batch": [
            point_pointer,
            rectangle_pointer,
            int_pointer,
            ctypes.c_size_t,
        ],
        "bs_spatial_index_create": [
            rectangle_pointer,
            ctypes.c_size_t,
            ctypes.c_size_t,
            ctypes.POINTER(spatial_index_pointer),
        ],
        "bs_spatial_index_destroy": [
            spatial_index_pointer,
        ],
        "bs_spatial_index_insert": [
            spatial_index_pointer,
            rectangle_pointer,
        ],
        "bs_spatial_index_query_candidates": [
            spatial_index_pointer,
            rectangle_pointer,
            size_pointer,
            ctypes.c_size_t,
            size_pointer,
        ],
        "bs_spatial_index_query_intersections": [
            spatial_index_pointer,
            rectangle_pointer,
            size_pointer,
            ctypes.c_size_t,
            size_pointer,
        ],
        "bs_spatial_index_clear": [
            spatial_index_pointer,
        ],
        "bs_spatial_index_size": [
            spatial_index_pointer,
            size_pointer,
        ],
    }

    configured = ng._configure_library(fake_library)

    assert configured is fake_library

    for name, expected_argtypes in expected_signatures.items():
        native_function = getattr(configured, name)

        assert native_function.argtypes == expected_argtypes, name

        expected_restype = None if name == "bs_spatial_index_destroy" else ctypes.c_int
        assert native_function.restype is expected_restype, name
