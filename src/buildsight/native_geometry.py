from __future__ import annotations

import ctypes
import os
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path


class _BSPoint2D(ctypes.Structure):
    _fields_ = [
        ("x", ctypes.c_double),
        ("y", ctypes.c_double),
    ]


class _BSLineSegment2D(ctypes.Structure):
    _fields_ = [
        ("start", _BSPoint2D),
        ("end", _BSPoint2D),
    ]


class _BSRectangle2D(ctypes.Structure):
    _fields_ = [
        ("minimum", _BSPoint2D),
        ("maximum", _BSPoint2D),
    ]


class _BSSpatialIndex(ctypes.Structure):
    pass


_BSSpatialIndexPointer = ctypes.POINTER(_BSSpatialIndex)


@dataclass(frozen=True, slots=True)
class Point2D:
    x: float
    y: float


@dataclass(frozen=True, slots=True)
class LineSegment2D:
    start: Point2D
    end: Point2D


@dataclass(frozen=True, slots=True)
class Rectangle2D:
    minimum: Point2D
    maximum: Point2D


BS_GEOMETRY_OK = 0
BS_GEOMETRY_INVALID_ARGUMENT = 1
BS_GEOMETRY_INTERNAL_ERROR = 2


_PROJECT_ROOT = Path(__file__).resolve().parents[2]

_DEFAULT_LIBRARY_PATH = _PROJECT_ROOT / "cpp" / "build" / "buildsight_geometry.dll"

_library: ctypes.CDLL | None = None
_dll_directory_handle = None


def _configure_library(library: ctypes.CDLL) -> ctypes.CDLL:
    library.bs_geometry_distance.argtypes = [
        ctypes.POINTER(_BSPoint2D),
        ctypes.POINTER(_BSPoint2D),
        ctypes.POINTER(ctypes.c_double),
    ]
    library.bs_geometry_distance.restype = ctypes.c_int

    library.bs_line_segment_length.argtypes = [
        ctypes.POINTER(_BSLineSegment2D),
        ctypes.POINTER(ctypes.c_double),
    ]
    library.bs_line_segment_length.restype = ctypes.c_int

    library.bs_rectangle_area.argtypes = [
        ctypes.POINTER(_BSRectangle2D),
        ctypes.POINTER(ctypes.c_double),
    ]
    library.bs_rectangle_area.restype = ctypes.c_int

    library.bs_rectangle_perimeter.argtypes = [
        ctypes.POINTER(_BSRectangle2D),
        ctypes.POINTER(ctypes.c_double),
    ]
    library.bs_rectangle_perimeter.restype = ctypes.c_int

    library.bs_geometry_distance_batch.argtypes = [
        ctypes.POINTER(_BSPoint2D),
        ctypes.POINTER(_BSPoint2D),
        ctypes.POINTER(ctypes.c_double),
        ctypes.c_size_t,
    ]
    library.bs_geometry_distance_batch.restype = ctypes.c_int

    library.bs_line_segment_length_batch.argtypes = [
        ctypes.POINTER(_BSLineSegment2D),
        ctypes.POINTER(ctypes.c_double),
        ctypes.c_size_t,
    ]
    library.bs_line_segment_length_batch.restype = ctypes.c_int

    library.bs_rectangle_area_batch.argtypes = [
        ctypes.POINTER(_BSRectangle2D),
        ctypes.POINTER(ctypes.c_double),
        ctypes.c_size_t,
    ]
    library.bs_rectangle_area_batch.restype = ctypes.c_int

    library.bs_rectangle_perimeter_batch.argtypes = [
        ctypes.POINTER(_BSRectangle2D),
        ctypes.POINTER(ctypes.c_double),
        ctypes.c_size_t,
    ]
    library.bs_rectangle_perimeter_batch.restype = ctypes.c_int

    library.bs_collection_bounds.argtypes = [
        ctypes.POINTER(_BSRectangle2D),
        ctypes.c_size_t,
        ctypes.POINTER(_BSRectangle2D),
    ]
    library.bs_collection_bounds.restype = ctypes.c_int

    library.bs_point_in_rectangle.argtypes = [
        ctypes.POINTER(_BSPoint2D),
        ctypes.POINTER(_BSRectangle2D),
        ctypes.POINTER(ctypes.c_int),
    ]
    library.bs_point_in_rectangle.restype = ctypes.c_int

    library.bs_rectangles_intersect.argtypes = [
        ctypes.POINTER(_BSRectangle2D),
        ctypes.POINTER(_BSRectangle2D),
        ctypes.POINTER(ctypes.c_int),
    ]
    library.bs_rectangles_intersect.restype = ctypes.c_int

    library.bs_point_in_rectangle_batch.argtypes = [
        ctypes.POINTER(_BSPoint2D),
        ctypes.POINTER(_BSRectangle2D),
        ctypes.POINTER(ctypes.c_int),
        ctypes.c_size_t,
    ]
    library.bs_point_in_rectangle_batch.restype = ctypes.c_int

    library.bs_spatial_index_create.argtypes = [
        ctypes.POINTER(_BSRectangle2D),
        ctypes.c_size_t,
        ctypes.c_size_t,
        ctypes.POINTER(_BSSpatialIndexPointer),
    ]
    library.bs_spatial_index_create.restype = ctypes.c_int

    library.bs_spatial_index_destroy.argtypes = [
        _BSSpatialIndexPointer,
    ]
    library.bs_spatial_index_destroy.restype = None

    library.bs_spatial_index_insert.argtypes = [
        _BSSpatialIndexPointer,
        ctypes.POINTER(_BSRectangle2D),
    ]
    library.bs_spatial_index_insert.restype = ctypes.c_int

    for function_name in (
        "bs_spatial_index_query_candidates",
        "bs_spatial_index_query_intersections",
    ):
        function = getattr(library, function_name)
        function.argtypes = [
            _BSSpatialIndexPointer,
            ctypes.POINTER(_BSRectangle2D),
            ctypes.POINTER(ctypes.c_size_t),
            ctypes.c_size_t,
            ctypes.POINTER(ctypes.c_size_t),
        ]
        function.restype = ctypes.c_int

    library.bs_spatial_index_clear.argtypes = [
        _BSSpatialIndexPointer,
    ]
    library.bs_spatial_index_clear.restype = ctypes.c_int

    library.bs_spatial_index_size.argtypes = [
        _BSSpatialIndexPointer,
        ctypes.POINTER(ctypes.c_size_t),
    ]
    library.bs_spatial_index_size.restype = ctypes.c_int

    return library


def _get_library() -> ctypes.CDLL:
    global _library
    global _dll_directory_handle

    if _library is not None:
        return _library

    if not _DEFAULT_LIBRARY_PATH.is_file():
        raise RuntimeError(
            "BuildSight native geometry DLL was not found at "
            f"{_DEFAULT_LIBRARY_PATH}. Build it before using native geometry."
        )

    if os.name == "nt" and _dll_directory_handle is None:
        runtime_directory = Path(
            os.environ.get(
                "BUILDSIGHT_NATIVE_RUNTIME_DIR",
                r"C:\msys64\ucrt64\bin",
            )
        )

        if runtime_directory.is_dir():
            _dll_directory_handle = os.add_dll_directory(str(runtime_directory))

    try:
        library = ctypes.CDLL(str(_DEFAULT_LIBRARY_PATH))
    except OSError as exc:
        raise RuntimeError(
            f"Unable to load the BuildSight native geometry DLL. Original loader error: {exc}"
        ) from exc

    _library = _configure_library(library)
    return _library


def _to_native_point(point: Point2D) -> _BSPoint2D:
    return _BSPoint2D(
        float(point.x),
        float(point.y),
    )


def _to_native_segment(segment: LineSegment2D) -> _BSLineSegment2D:
    return _BSLineSegment2D(
        _to_native_point(segment.start),
        _to_native_point(segment.end),
    )


def _to_native_rectangle(rectangle: Rectangle2D) -> _BSRectangle2D:
    return _BSRectangle2D(
        _to_native_point(rectangle.minimum),
        _to_native_point(rectangle.maximum),
    )


def _check_status(status: int, operation: str) -> None:
    if status == BS_GEOMETRY_OK:
        return

    if status == BS_GEOMETRY_INVALID_ARGUMENT:
        raise ValueError(f"Native geometry rejected the input for {operation}.")

    if status == BS_GEOMETRY_INTERNAL_ERROR:
        raise RuntimeError(f"Native geometry encountered an internal error during {operation}.")

    raise RuntimeError(f"Native geometry returned unknown status {status} during {operation}.")


def _execute(
    operation: str,
    native_function: Callable,
    *arguments: object,
) -> float:
    result = ctypes.c_double(0.0)

    status = native_function(
        *arguments,
        ctypes.byref(result),
    )

    _check_status(status, operation)

    return result.value


def _execute_batch(
    operation: str,
    native_function: Callable,
    native_inputs: object,
) -> list[float]:
    count = len(native_inputs)

    if count == 0:
        return []

    results = (ctypes.c_double * count)()

    status = native_function(
        native_inputs,
        results,
        count,
    )

    _check_status(status, operation)

    return list(results)


def distance(first: Point2D, second: Point2D) -> float:
    native_first = _to_native_point(first)
    native_second = _to_native_point(second)

    library = _get_library()

    return _execute(
        "point distance",
        library.bs_geometry_distance,
        ctypes.byref(native_first),
        ctypes.byref(native_second),
    )


def segment_length(segment: LineSegment2D) -> float:
    native_segment = _to_native_segment(segment)

    library = _get_library()

    return _execute(
        "line segment length",
        library.bs_line_segment_length,
        ctypes.byref(native_segment),
    )


def rectangle_area(rectangle: Rectangle2D) -> float:
    native_rectangle = _to_native_rectangle(rectangle)

    library = _get_library()

    return _execute(
        "rectangle area",
        library.bs_rectangle_area,
        ctypes.byref(native_rectangle),
    )


def rectangle_perimeter(rectangle: Rectangle2D) -> float:
    native_rectangle = _to_native_rectangle(rectangle)

    library = _get_library()

    return _execute(
        "rectangle perimeter",
        library.bs_rectangle_perimeter,
        ctypes.byref(native_rectangle),
    )


def distance_batch(
    first: Sequence[Point2D],
    second: Sequence[Point2D],
) -> list[float]:
    if len(first) != len(second):
        raise ValueError("Distance batch inputs must have equal lengths.")

    count = len(first)
    if count == 0:
        return []

    native_first = (_BSPoint2D * count)(*(_to_native_point(point) for point in first))
    native_second = (_BSPoint2D * count)(*(_to_native_point(point) for point in second))

    library = _get_library()
    results = (ctypes.c_double * count)()

    status = library.bs_geometry_distance_batch(
        native_first,
        native_second,
        results,
        count,
    )

    _check_status(status, "point distance batch")
    return list(results)


def segment_length_batch(
    segments: Sequence[LineSegment2D],
) -> list[float]:
    count = len(segments)
    if count == 0:
        return []

    native_segments = (_BSLineSegment2D * count)(
        *(_to_native_segment(segment) for segment in segments)
    )

    library = _get_library()

    return _execute_batch(
        "line segment length batch",
        library.bs_line_segment_length_batch,
        native_segments,
    )


def rectangle_area_batch(
    rectangles: Sequence[Rectangle2D],
) -> list[float]:
    count = len(rectangles)
    if count == 0:
        return []

    native_rectangles = (_BSRectangle2D * count)(
        *(_to_native_rectangle(rectangle) for rectangle in rectangles)
    )

    library = _get_library()

    return _execute_batch(
        "rectangle area batch",
        library.bs_rectangle_area_batch,
        native_rectangles,
    )


def rectangle_perimeter_batch(
    rectangles: Sequence[Rectangle2D],
) -> list[float]:
    count = len(rectangles)
    if count == 0:
        return []

    native_rectangles = (_BSRectangle2D * count)(
        *(_to_native_rectangle(rectangle) for rectangle in rectangles)
    )

    library = _get_library()

    return _execute_batch(
        "rectangle perimeter batch",
        library.bs_rectangle_perimeter_batch,
        native_rectangles,
    )


def collection_bounds(
    rectangles: Sequence[Rectangle2D],
) -> Rectangle2D:
    count = len(rectangles)

    if count == 0:
        raise ValueError("Rectangle collection must not be empty.")

    native_rectangles = (_BSRectangle2D * count)(
        *(_to_native_rectangle(rectangle) for rectangle in rectangles)
    )

    library = _get_library()
    result = _BSRectangle2D()

    status = library.bs_collection_bounds(
        native_rectangles,
        count,
        ctypes.byref(result),
    )

    _check_status(status, "collection bounds")

    return Rectangle2D(
        minimum=Point2D(result.minimum.x, result.minimum.y),
        maximum=Point2D(result.maximum.x, result.maximum.y),
    )


def point_in_rectangle(
    point: Point2D,
    rectangle: Rectangle2D,
) -> bool:
    native_point = _to_native_point(point)
    native_rectangle = _to_native_rectangle(rectangle)
    result = ctypes.c_int(0)

    library = _get_library()

    status = library.bs_point_in_rectangle(
        ctypes.byref(native_point),
        ctypes.byref(native_rectangle),
        ctypes.byref(result),
    )

    _check_status(status, "point in rectangle")

    return bool(result.value)


def rectangles_intersect(
    first: Rectangle2D,
    second: Rectangle2D,
) -> bool:
    native_first = _to_native_rectangle(first)
    native_second = _to_native_rectangle(second)
    result = ctypes.c_int(0)

    library = _get_library()

    status = library.bs_rectangles_intersect(
        ctypes.byref(native_first),
        ctypes.byref(native_second),
        ctypes.byref(result),
    )

    _check_status(status, "rectangle intersection")

    return bool(result.value)


def point_in_rectangle_batch(
    points: Sequence[Point2D],
    rectangle: Rectangle2D,
) -> list[bool]:
    count = len(points)

    if count == 0:
        return []

    native_points = (_BSPoint2D * count)(*(_to_native_point(point) for point in points))
    native_rectangle = _to_native_rectangle(rectangle)
    results = (ctypes.c_int * count)()

    library = _get_library()

    status = library.bs_point_in_rectangle_batch(
        native_points,
        ctypes.byref(native_rectangle),
        results,
        count,
    )

    _check_status(status, "point in rectangle batch")

    return [bool(result) for result in results]


class UniformGridSpatialIndex:
    """Python owner for the native uniform-grid spatial index."""

    def __init__(
        self,
        bounds: Rectangle2D,
        rows: int,
        columns: int,
    ) -> None:
        if isinstance(rows, bool) or not isinstance(rows, int):
            raise TypeError("rows must be an integer.")
        if isinstance(columns, bool) or not isinstance(columns, int):
            raise TypeError("columns must be an integer.")
        if rows <= 0 or columns <= 0:
            raise ValueError("rows and columns must be positive.")

        native_bounds = _to_native_rectangle(bounds)
        self._library = _get_library()
        self._handle = _BSSpatialIndexPointer()

        status = self._library.bs_spatial_index_create(
            ctypes.byref(native_bounds),
            rows,
            columns,
            ctypes.byref(self._handle),
        )
        _check_status(status, "spatial index creation")

        if not self._handle:
            raise RuntimeError("Native spatial index creation returned a null handle.")

    def _ensure_open(self) -> None:
        if not self._handle:
            raise RuntimeError("Spatial index is closed.")

    def insert(self, rectangle: Rectangle2D) -> None:
        self._ensure_open()
        native_rectangle = _to_native_rectangle(rectangle)

        status = self._library.bs_spatial_index_insert(
            self._handle,
            ctypes.byref(native_rectangle),
        )
        _check_status(status, "spatial index insertion")

    def _query(
        self,
        rectangle: Rectangle2D,
        function_name: str,
    ) -> list[int]:
        self._ensure_open()
        native_rectangle = _to_native_rectangle(rectangle)
        function = getattr(self._library, function_name)
        required_count = ctypes.c_size_t(0)

        status = function(
            self._handle,
            ctypes.byref(native_rectangle),
            None,
            0,
            ctypes.byref(required_count),
        )

        if status not in (
            BS_GEOMETRY_OK,
            BS_GEOMETRY_INVALID_ARGUMENT,
        ):
            _check_status(status, "spatial index query sizing")

        count = required_count.value

        if count == 0:
            _check_status(status, "spatial index query sizing")
            return []

        indices = (ctypes.c_size_t * count)()

        status = function(
            self._handle,
            ctypes.byref(native_rectangle),
            indices,
            count,
            ctypes.byref(required_count),
        )
        _check_status(status, "spatial index query")

        if required_count.value != count:
            raise RuntimeError(
                "Spatial index changed during a query. Concurrent mutation is not supported."
            )

        return list(indices)

    def query_candidates(self, rectangle: Rectangle2D) -> list[int]:
        """Return sorted unique insertion indices from overlapping grid cells."""
        return self._query(
            rectangle,
            "bs_spatial_index_query_candidates",
        )

    def query_intersections(self, rectangle: Rectangle2D) -> list[int]:
        """Return insertion indices for exact rectangle intersections."""
        return self._query(
            rectangle,
            "bs_spatial_index_query_intersections",
        )

    def clear(self) -> None:
        self._ensure_open()
        status = self._library.bs_spatial_index_clear(self._handle)
        _check_status(status, "spatial index clear")

    @property
    def size(self) -> int:
        self._ensure_open()
        result = ctypes.c_size_t(0)

        status = self._library.bs_spatial_index_size(
            self._handle,
            ctypes.byref(result),
        )
        _check_status(status, "spatial index size")
        return result.value

    def close(self) -> None:
        """Release the native handle. Safe to call more than once."""
        handle = getattr(self, "_handle", None)
        if handle:
            self._library.bs_spatial_index_destroy(handle)
            self._handle = _BSSpatialIndexPointer()

    def __enter__(self) -> UniformGridSpatialIndex:
        self._ensure_open()
        return self

    def __exit__(self, exc_type, exc_value, traceback) -> None:
        self.close()

    def __del__(self) -> None:
        try:
            self.close()
        except Exception:
            pass
