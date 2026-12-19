from math import hypot

from buildsight.ingestion.schemas import (
    DrawingGeometryValidationRequest,
    DrawingGeometryValidationResponse,
)

MAX_RETURNED_ISSUES = 20_000


class DrawingGeometryValidationError(Exception):
    """Raised when drawing geometry quality validation fails."""


def _geometry_key(geometry):
    """Create a canonical key for duplicate geometry detection."""

    first = (geometry.x1, geometry.y1)
    second = (geometry.x2, geometry.y2)

    if geometry.geometry_type == "line":
        endpoints = sorted((first, second))
        return ("line", *endpoints[0], *endpoints[1])

    return (
        "rectangle",
        geometry.x1,
        geometry.y1,
        geometry.x2,
        geometry.y2,
    )


def _iter_duplicate_issues(geometries):
    """Yield duplicate geometry findings in input order."""

    seen = {}

    for index, geometry in enumerate(geometries):
        key = _geometry_key(geometry)

        if key in seen:
            yield {
                "issue_type": "duplicate_geometry",
                "severity": "warning",
                "message": "Geometry duplicates an earlier primitive.",
                "geometry_indices": [seen[key], index],
            }
        else:
            seen[key] = index


def _iter_line_length_issues(request):
    """Yield lines outside the configured length thresholds."""

    for index, geometry in enumerate(request.geometries):
        if geometry.geometry_type != "line":
            continue

        length = hypot(
            geometry.x2 - geometry.x1,
            geometry.y2 - geometry.y1,
        )

        if length < request.minimum_line_length:
            yield {
                "issue_type": "short_line",
                "severity": "warning",
                "message": (
                    f"Line length {length:.6g} is below the minimum "
                    f"of {request.minimum_line_length:.6g} drawing units."
                ),
                "geometry_indices": [index],
            }

        elif length > request.maximum_line_length:
            yield {
                "issue_type": "long_line",
                "severity": "warning",
                "message": (
                    f"Line length {length:.6g} exceeds the maximum "
                    f"of {request.maximum_line_length:.6g} drawing units."
                ),
                "geometry_indices": [index],
            }


def _iter_rectangle_overlap_issues(geometries):
    """Yield rectangle pairs with positive-area intersections."""

    rectangles = [
        (index, geometry)
        for index, geometry in enumerate(geometries)
        if geometry.geometry_type == "rectangle"
    ]

    for position, (first_index, first) in enumerate(rectangles):
        for second_index, second in rectangles[position + 1 :]:
            overlap_width = min(first.x2, second.x2) - max(
                first.x1,
                second.x1,
            )
            overlap_height = min(first.y2, second.y2) - max(
                first.y1,
                second.y1,
            )

            if overlap_width > 0 and overlap_height > 0:
                yield {
                    "issue_type": "overlapping_rectangles",
                    "severity": "warning",
                    "message": ("Rectangles intersect with positive overlap area."),
                    "geometry_indices": [first_index, second_index],
                }


def validate_drawing_geometry(
    request: DrawingGeometryValidationRequest,
) -> DrawingGeometryValidationResponse:
    """Validate supplied geometry with bounded issue storage."""

    try:
        issues = []
        issue_count = 0

        generators = []

        if request.check_duplicates:
            generators.append(_iter_duplicate_issues(request.geometries))

        generators.append(_iter_line_length_issues(request))

        if request.check_rectangle_overlaps:
            generators.append(_iter_rectangle_overlap_issues(request.geometries))

        for generator in generators:
            for issue in generator:
                issue_count += 1

                if len(issues) < MAX_RETURNED_ISSUES:
                    issues.append(issue)

        return DrawingGeometryValidationResponse(
            page_number=request.page_number,
            geometry_count=len(request.geometries),
            issue_count=issue_count,
            is_valid=issue_count == 0,
            issues_truncated=issue_count > MAX_RETURNED_ISSUES,
            issues=issues,
        )

    except Exception as exc:
        raise DrawingGeometryValidationError("Unable to validate drawing geometry.") from exc
