#include "buildsight/geometry_c.h"
#include "buildsight/geometry.hpp"

#include <memory>
#include <stdexcept>
#include <vector>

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

BSGeometryStatus bs_geometry_distance_batch(
    const BSPoint2D* first,
    const BSPoint2D* second,
    double* results,
    size_t count
) {
    if (count == 0) {
        return BS_GEOMETRY_OK;
    }

    if (first == nullptr || second == nullptr || results == nullptr) {
        return BS_GEOMETRY_INVALID_ARGUMENT;
    }

    try {
        std::vector<buildsight::geometry::Point2D> native_first;
        std::vector<buildsight::geometry::Point2D> native_second;

        native_first.reserve(count);
        native_second.reserve(count);

        for (size_t index = 0; index < count; ++index) {
            native_first.push_back(convert_point(first[index]));
            native_second.push_back(convert_point(second[index]));
        }

        buildsight::geometry::distance_batch(
            native_first.data(),
            native_second.data(),
            results,
            count
        );

        return BS_GEOMETRY_OK;
    } catch (...) {
        return translate_exception();
    }
}

BSGeometryStatus bs_line_segment_length_batch(
    const BSLineSegment2D* segments,
    double* results,
    size_t count
) {
    if (count == 0) {
        return BS_GEOMETRY_OK;
    }

    if (segments == nullptr || results == nullptr) {
        return BS_GEOMETRY_INVALID_ARGUMENT;
    }

    try {
        std::vector<buildsight::geometry::LineSegment2D> native_segments;
        native_segments.reserve(count);

        for (size_t index = 0; index < count; ++index) {
            native_segments.push_back({
                convert_point(segments[index].start),
                convert_point(segments[index].end)
            });
        }

        buildsight::geometry::segment_length_batch(
            native_segments.data(),
            results,
            count
        );

        return BS_GEOMETRY_OK;
    } catch (...) {
        return translate_exception();
    }
}

BSGeometryStatus bs_rectangle_area_batch(
    const BSRectangle2D* rectangles,
    double* results,
    size_t count
) {
    if (count == 0) {
        return BS_GEOMETRY_OK;
    }

    if (rectangles == nullptr || results == nullptr) {
        return BS_GEOMETRY_INVALID_ARGUMENT;
    }

    try {
        std::vector<buildsight::geometry::Rectangle2D> native_rectangles;
        native_rectangles.reserve(count);

        for (size_t index = 0; index < count; ++index) {
            native_rectangles.push_back({
                convert_point(rectangles[index].minimum),
                convert_point(rectangles[index].maximum)
            });
        }

        buildsight::geometry::rectangle_area_batch(
            native_rectangles.data(),
            results,
            count
        );

        return BS_GEOMETRY_OK;
    } catch (...) {
        return translate_exception();
    }
}

BSGeometryStatus bs_rectangle_perimeter_batch(
    const BSRectangle2D* rectangles,
    double* results,
    size_t count
) {
    if (count == 0) {
        return BS_GEOMETRY_OK;
    }

    if (rectangles == nullptr || results == nullptr) {
        return BS_GEOMETRY_INVALID_ARGUMENT;
    }

    try {
        std::vector<buildsight::geometry::Rectangle2D> native_rectangles;
        native_rectangles.reserve(count);

        for (size_t index = 0; index < count; ++index) {
            native_rectangles.push_back({
                convert_point(rectangles[index].minimum),
                convert_point(rectangles[index].maximum)
            });
        }

        buildsight::geometry::rectangle_perimeter_batch(
            native_rectangles.data(),
            results,
            count
        );

        return BS_GEOMETRY_OK;
    } catch (...) {
        return translate_exception();
    }
}

BSGeometryStatus bs_collection_bounds(
    const BSRectangle2D* rectangles,
    size_t count,
    BSRectangle2D* result
) {
    if (rectangles == nullptr || result == nullptr || count == 0) {
        return BS_GEOMETRY_INVALID_ARGUMENT;
    }

    try {
        std::vector<buildsight::geometry::Rectangle2D> native;
        native.reserve(count);

        for (size_t i = 0; i < count; ++i) {
            native.push_back({
                convert_point(rectangles[i].minimum),
                convert_point(rectangles[i].maximum)
            });
        }

        const auto bounds = buildsight::geometry::collection_bounds(
            native.data(), count
        );

        *result = {
            {bounds.minimum.x, bounds.minimum.y},
            {bounds.maximum.x, bounds.maximum.y}
        };

        return BS_GEOMETRY_OK;
    } catch (...) {
        return translate_exception();
    }
}

BSGeometryStatus bs_point_in_rectangle(
    const BSPoint2D* point,
    const BSRectangle2D* rectangle,
    int* result
) {
    if (point == nullptr || rectangle == nullptr || result == nullptr) {
        return BS_GEOMETRY_INVALID_ARGUMENT;
    }

    try {
        const buildsight::geometry::Rectangle2D native_rectangle{
            convert_point(rectangle->minimum),
            convert_point(rectangle->maximum)
        };

        const bool inside = buildsight::geometry::point_in_rectangle(
            convert_point(*point), native_rectangle
        );

        *result = inside ? 1 : 0;
        return BS_GEOMETRY_OK;
    } catch (...) {
        return translate_exception();
    }
}

BSGeometryStatus bs_rectangles_intersect(
    const BSRectangle2D* first,
    const BSRectangle2D* second,
    int* result
) {
    if (first == nullptr || second == nullptr || result == nullptr) {
        return BS_GEOMETRY_INVALID_ARGUMENT;
    }

    try {
        const buildsight::geometry::Rectangle2D native_first{
            convert_point(first->minimum),
            convert_point(first->maximum)
        };

        const buildsight::geometry::Rectangle2D native_second{
            convert_point(second->minimum),
            convert_point(second->maximum)
        };

        const bool intersects = buildsight::geometry::rectangles_intersect(
            native_first, native_second
        );

        *result = intersects ? 1 : 0;
        return BS_GEOMETRY_OK;
    } catch (...) {
        return translate_exception();
    }
}

BSGeometryStatus bs_point_in_rectangle_batch(
    const BSPoint2D* points,
    const BSRectangle2D* rectangle,
    int* results,
    size_t count
) {
    if (count == 0) {
        return BS_GEOMETRY_OK;
    }

    if (points == nullptr || rectangle == nullptr || results == nullptr) {
        return BS_GEOMETRY_INVALID_ARGUMENT;
    }

    try {
        const buildsight::geometry::Rectangle2D native_rectangle{
            convert_point(rectangle->minimum),
            convert_point(rectangle->maximum)
        };

        std::vector<buildsight::geometry::Point2D> native_points;
        native_points.reserve(count);

        for (size_t i = 0; i < count; ++i) {
            native_points.push_back(convert_point(points[i]));
        }

        // Use temporary storage so failures never partially
        // modify the caller's output buffer.
        auto native_results = std::make_unique<bool[]>(count);

        buildsight::geometry::point_in_rectangle_batch(
            native_points.data(),
            native_rectangle,
            native_results.get(),
            count
        );

        for (size_t i = 0; i < count; ++i) {
            results[i] = native_results[i] ? 1 : 0;
        }

        return BS_GEOMETRY_OK;
    } catch (...) {
        return translate_exception();
    }
}
}  // extern "C"
