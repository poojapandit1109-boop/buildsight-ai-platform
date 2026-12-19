from math import atan2, degrees, hypot

from buildsight.ingestion.schemas import (
    DrawingComponentCandidate,
    DrawingComponentDetectionRequest,
    DrawingComponentDetectionResponse,
)


class DrawingComponentDetectionError(Exception):
    """Raised when drawing component candidate detection fails."""


def detect_drawing_components(
    request: DrawingComponentDetectionRequest,
) -> DrawingComponentDetectionResponse:
    """Detect evidence-backed geometric component candidates."""

    try:
        candidates = []

        for index, geometry in enumerate(request.geometries):
            if geometry.geometry_type == "line":
                delta_x = abs(geometry.x2 - geometry.x1)
                delta_y = abs(geometry.y2 - geometry.y1)

                length = hypot(delta_x, delta_y)

                if length < request.minimum_wall_axis_length:
                    continue

                angle = degrees(atan2(delta_y, delta_x))

                if angle <= request.line_angle_tolerance_degrees:
                    orientation = "horizontal"
                elif (90.0 - angle) <= request.line_angle_tolerance_degrees:
                    orientation = "vertical"
                else:
                    continue

                candidates.append(
                    DrawingComponentCandidate(
                        geometry_index=index,
                        candidate_type="wall_axis_candidate",
                        geometry_type="line",
                        evidence=[
                            "length_meets_minimum",
                            f"{orientation}_orientation",
                        ],
                        orientation=orientation,
                        length=length,
                    )
                )

            elif geometry.geometry_type == "rectangle":
                width = geometry.x2 - geometry.x1
                height = geometry.y2 - geometry.y1
                area = width * height

                if area < request.minimum_rectangle_area:
                    continue

                candidates.append(
                    DrawingComponentCandidate(
                        geometry_index=index,
                        candidate_type="rectangular_feature_candidate",
                        geometry_type="rectangle",
                        evidence=["area_meets_minimum"],
                        area=area,
                        aspect_ratio=width / height,
                    )
                )

        return DrawingComponentDetectionResponse(
            page_number=request.page_number,
            geometry_count=len(request.geometries),
            candidate_count=len(candidates),
            candidates=candidates,
        )

    except Exception as exc:
        raise DrawingComponentDetectionError(
            "Unable to detect drawing component candidates."
        ) from exc
