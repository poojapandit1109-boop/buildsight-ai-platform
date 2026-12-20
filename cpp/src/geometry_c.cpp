#include "buildsight/geometry_c.h"
#include "buildsight/geometry.hpp"

#include <stdexcept>

namespace {

buildsight::geometry::Point2D convert_point(
    const BSPoint2D& point
) {
    return {
        point.x,
        point.y
    };
}

BSGeometryStatus translate_exception() noexcept {
    try {
        throw;
    } catch (const std::invalid_argument&) {
        return BS_GEOMETRY_INVALID_ARGUMENT;
    } catch (...) {
        return BS_GEOMETRY_INTERNAL_ERROR;
    }
}

}  // namespace

extern "C" {

BSGeometryStatus bs_geometry_distance(
    const BSPoint2D* first,
    const BSPoint2D* second,
    double* result
) {
    if (first == nullptr || second == nullptr || result == nullptr) {
        return BS_GEOMETRY_INVALID_ARGUMENT;
    }

    try {
        *result = buildsight::geometry::distance(
            convert_point(*first),
            convert_point(*second)
        );

        return BS_GEOMETRY_OK;
    } catch (...) {
        return translate_exception();
    }
}

BSGeometryStatus bs_line_segment_length(
    const BSLineSegment2D* segment,
    double* result
) {
    if (segment == nullptr || result == nullptr) {
        return BS_GEOMETRY_INVALID_ARGUMENT;
    }

    try {
        buildsight::geometry::LineSegment2D native_segment{
            convert_point(segment->start),
            convert_point(segment->end)
        };

        *result = native_segment.length();

        return BS_GEOMETRY_OK;
    } catch (...) {
        return translate_exception();
    }
}

BSGeometryStatus bs_rectangle_area(
    const BSRectangle2D* rectangle,
    double* result
) {
    if (rectangle == nullptr || result == nullptr) {
        return BS_GEOMETRY_INVALID_ARGUMENT;
    }

    try {
        buildsight::geometry::Rectangle2D native_rectangle{
            convert_point(rectangle->minimum),
            convert_point(rectangle->maximum)
        };

        *result = native_rectangle.area();

        return BS_GEOMETRY_OK;
    } catch (...) {
        return translate_exception();
    }
}

BSGeometryStatus bs_rectangle_perimeter(
    const BSRectangle2D* rectangle,
    double* result
) {
    if (rectangle == nullptr || result == nullptr) {
        return BS_GEOMETRY_INVALID_ARGUMENT;
    }

    try {
        buildsight::geometry::Rectangle2D native_rectangle{
            convert_point(rectangle->minimum),
            convert_point(rectangle->maximum)
        };

        *result = native_rectangle.perimeter();

        return BS_GEOMETRY_OK;
    } catch (...) {
        return translate_exception();
    }
}

}  // extern "C"
