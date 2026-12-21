#include "buildsight/spatial_index.hpp"

#include <algorithm>
#include <cmath>
#include <limits>
#include <stdexcept>
#include <vector>

namespace buildsight::geometry {

namespace {

constexpr std::size_t maximum_grid_cells = 1'000'000;

std::size_t coordinate_to_cell(
    double coordinate,
    double minimum,
    double cell_size,
    std::size_t cell_count
) {
    const double position = (coordinate - minimum) / cell_size;

    if (position <= 0.0) {
        return 0;
    }

    const double maximum_index =
        static_cast<double>(cell_count - 1);

    if (position >= maximum_index) {
        return cell_count - 1;
    }

    return static_cast<std::size_t>(std::floor(position));
}

}  // namespace

UniformGridSpatialIndex::UniformGridSpatialIndex(
    const Rectangle2D& bounds,
    std::size_t rows,
    std::size_t columns
)
    : bounds_(bounds),
      rows_(rows),
      columns_(columns),
      cell_width_(0.0),
      cell_height_(0.0) {

    bounds_.validate();

    if (rows_ == 0 || columns_ == 0) {
        throw std::invalid_argument(
            "Grid rows and columns must be positive."
        );
    }

    if (columns_ > maximum_grid_cells / rows_) {
        throw std::invalid_argument(
            "Grid exceeds the maximum supported cell count."
        );
    }

    cell_width_ = bounds_.width() /
        static_cast<double>(columns_);

    cell_height_ = bounds_.height() /
        static_cast<double>(rows_);

    if (
        !std::isfinite(cell_width_) ||
        !std::isfinite(cell_height_) ||
        cell_width_ <= 0.0 ||
        cell_height_ <= 0.0
    ) {
        throw std::invalid_argument(
            "Grid cell dimensions must be finite and positive."
        );
    }

    cells_.resize(rows_ * columns_);
}

void UniformGridSpatialIndex::validate_within_bounds(
    const Rectangle2D& rectangle
) const {
    rectangle.validate();

    if (
        rectangle.minimum.x < bounds_.minimum.x ||
        rectangle.minimum.y < bounds_.minimum.y ||
        rectangle.maximum.x > bounds_.maximum.x ||
        rectangle.maximum.y > bounds_.maximum.y
    ) {
        throw std::invalid_argument(
            "Rectangle must be completely inside grid bounds."
        );
    }
}

UniformGridSpatialIndex::CellRange
UniformGridSpatialIndex::cell_range(
    const Rectangle2D& rectangle
) const {
    validate_within_bounds(rectangle);

    return CellRange{
        coordinate_to_cell(
            rectangle.minimum.y,
            bounds_.minimum.y,
            cell_height_,
            rows_
        ),
        coordinate_to_cell(
            rectangle.maximum.y,
            bounds_.minimum.y,
            cell_height_,
            rows_
        ),
        coordinate_to_cell(
            rectangle.minimum.x,
            bounds_.minimum.x,
            cell_width_,
            columns_
        ),
        coordinate_to_cell(
            rectangle.maximum.x,
            bounds_.minimum.x,
            cell_width_,
            columns_
        )
    };
}

void UniformGridSpatialIndex::insert(
    const Rectangle2D& rectangle
) {
    const CellRange range = cell_range(rectangle);

    if (rectangles_.size() == rectangles_.max_size()) {
        throw std::length_error(
            "Spatial index has reached its maximum rectangle count."
        );
    }

    const std::size_t rectangle_index = rectangles_.size();

    // Reserve every affected bucket before changing logical contents.
    // If allocation fails, existing index entries remain unchanged.
    for (
        std::size_t row = range.minimum_row;
        row <= range.maximum_row;
        ++row
    ) {
        for (
            std::size_t column = range.minimum_column;
            column <= range.maximum_column;
            ++column
        ) {
            const std::size_t cell_index =
                row * columns_ + column;
            auto& bucket = cells_[cell_index];

            if (bucket.size() == bucket.max_size()) {
                throw std::length_error(
                    "Spatial index cell has reached its maximum capacity."
                );
            }

            bucket.reserve(bucket.size() + 1);
        }
    }

    rectangles_.push_back(rectangle);

    // All bucket capacities are now sufficient. Appending size_t indices
    // cannot allocate, so the logical update completes consistently.
    for (
        std::size_t row = range.minimum_row;
        row <= range.maximum_row;
        ++row
    ) {
        for (
            std::size_t column = range.minimum_column;
            column <= range.maximum_column;
            ++column
        ) {
            const std::size_t cell_index =
                row * columns_ + column;

            cells_[cell_index].push_back(rectangle_index);
        }
    }
}

std::vector<std::size_t>
UniformGridSpatialIndex::query_candidates(
    const Rectangle2D& rectangle
) const {
    const CellRange range = cell_range(rectangle);

    std::vector<unsigned char> seen(rectangles_.size(), 0);
    std::vector<std::size_t> candidates;

    for (
        std::size_t row = range.minimum_row;
        row <= range.maximum_row;
        ++row
    ) {
        for (
            std::size_t column = range.minimum_column;
            column <= range.maximum_column;
            ++column
        ) {
            const std::size_t cell_index =
                row * columns_ + column;

            for (const std::size_t index : cells_[cell_index]) {
                if (seen[index] == 0) {
                    seen[index] = 1;
                    candidates.push_back(index);
                }
            }
        }
    }

    std::sort(candidates.begin(), candidates.end());

    return candidates;
}

std::vector<std::size_t>
UniformGridSpatialIndex::query_intersections(
    const Rectangle2D& rectangle
) const {
    const std::vector<std::size_t> candidates =
        query_candidates(rectangle);

    std::vector<std::size_t> intersections;

    for (const std::size_t index : candidates) {
        if (rectangles_intersect(rectangles_[index], rectangle)) {
            intersections.push_back(index);
        }
    }

    return intersections;
}

void UniformGridSpatialIndex::clear() noexcept {
    rectangles_.clear();

    for (auto& cell : cells_) {
        cell.clear();
    }
}

std::size_t UniformGridSpatialIndex::size() const noexcept {
    return rectangles_.size();
}

std::size_t UniformGridSpatialIndex::rows() const noexcept {
    return rows_;
}

std::size_t UniformGridSpatialIndex::columns() const noexcept {
    return columns_;
}

const Rectangle2D&
UniformGridSpatialIndex::bounds() const noexcept {
    return bounds_;
}

}  // namespace buildsight::geometry