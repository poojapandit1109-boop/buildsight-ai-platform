#include "buildsight/geometry_c.h"
#include "buildsight/spatial_index.hpp"

#include <algorithm>
#include <memory>
#include <stdexcept>
#include <vector>

struct BSSpatialIndex {
    buildsight::geometry::UniformGridSpatialIndex implementation;

    BSSpatialIndex(
        const buildsight::geometry::Rectangle2D& bounds,
        size_t rows,
        size_t columns
    )
        : implementation(bounds, rows, columns) {}
};

namespace {

buildsight::geometry::Point2D convert_spatial_point(
    const BSPoint2D& point
) {
    return {point.x, point.y};
}

buildsight::geometry::Rectangle2D convert_spatial_rectangle(
    const BSRectangle2D& rectangle
) {
    return {
        convert_spatial_point(rectangle.minimum),
        convert_spatial_point(rectangle.maximum)
    };
}

BSGeometryStatus translate_spatial_exception() noexcept {
    try {
        throw;
    } catch (const std::invalid_argument&) {
        return BS_GEOMETRY_INVALID_ARGUMENT;
    } catch (...) {
        return BS_GEOMETRY_INTERNAL_ERROR;
    }
}

template <typename QueryFunction>
BSGeometryStatus execute_spatial_query(
    const BSSpatialIndex* index,
    const BSRectangle2D* rectangle,
    size_t* indices,
    size_t capacity,
    size_t* required_count,
    QueryFunction query_function
) {
    if (
        index == nullptr ||
        rectangle == nullptr ||
        required_count == nullptr ||
        (capacity > 0 && indices == nullptr)
    ) {
        return BS_GEOMETRY_INVALID_ARGUMENT;
    }

    try {
        const auto query = convert_spatial_rectangle(*rectangle);
        const auto results = query_function(
            index->implementation,
            query
        );

        *required_count = results.size();

        if (capacity < results.size()) {
            return BS_GEOMETRY_INVALID_ARGUMENT;
        }

        if (!results.empty()) {
            std::copy(
                results.begin(),
                results.end(),
                indices
            );
        }

        return BS_GEOMETRY_OK;
    } catch (...) {
        return translate_spatial_exception();
    }
}

}  // namespace

extern "C" {

BSGeometryStatus bs_spatial_index_create(
    const BSRectangle2D* bounds,
    size_t rows,
    size_t columns,
    BSSpatialIndex** result
) {
    if (bounds == nullptr || result == nullptr) {
        return BS_GEOMETRY_INVALID_ARGUMENT;
    }

    *result = nullptr;

    try {
        const auto native_bounds = convert_spatial_rectangle(*bounds);

        auto index = std::make_unique<BSSpatialIndex>(
            native_bounds,
            rows,
            columns
        );

        *result = index.release();

        return BS_GEOMETRY_OK;
    } catch (...) {
        return translate_spatial_exception();
    }
}

void bs_spatial_index_destroy(BSSpatialIndex* index) {
    delete index;
}

BSGeometryStatus bs_spatial_index_insert(
    BSSpatialIndex* index,
    const BSRectangle2D* rectangle
) {
    if (index == nullptr || rectangle == nullptr) {
        return BS_GEOMETRY_INVALID_ARGUMENT;
    }

    try {
        index->implementation.insert(
            convert_spatial_rectangle(*rectangle)
        );

        return BS_GEOMETRY_OK;
    } catch (...) {
        return translate_spatial_exception();
    }
}

BSGeometryStatus bs_spatial_index_query_candidates(
    const BSSpatialIndex* index,
    const BSRectangle2D* rectangle,
    size_t* indices,
    size_t capacity,
    size_t* required_count
) {
    return execute_spatial_query(
        index,
        rectangle,
        indices,
        capacity,
        required_count,
        [](const auto& native_index, const auto& query) {
            return native_index.query_candidates(query);
        }
    );
}

BSGeometryStatus bs_spatial_index_query_intersections(
    const BSSpatialIndex* index,
    const BSRectangle2D* rectangle,
    size_t* indices,
    size_t capacity,
    size_t* required_count
) {
    return execute_spatial_query(
        index,
        rectangle,
        indices,
        capacity,
        required_count,
        [](const auto& native_index, const auto& query) {
            return native_index.query_intersections(query);
        }
    );
}

BSGeometryStatus bs_spatial_index_clear(BSSpatialIndex* index) {
    if (index == nullptr) {
        return BS_GEOMETRY_INVALID_ARGUMENT;
    }

    try {
        index->implementation.clear();
        return BS_GEOMETRY_OK;
    } catch (...) {
        return translate_spatial_exception();
    }
}

BSGeometryStatus bs_spatial_index_size(
    const BSSpatialIndex* index,
    size_t* result
) {
    if (index == nullptr || result == nullptr) {
        return BS_GEOMETRY_INVALID_ARGUMENT;
    }

    *result = index->implementation.size();
    return BS_GEOMETRY_OK;
}

}  // extern "C"