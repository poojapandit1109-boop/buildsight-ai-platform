#pragma once

#include "buildsight/geometry.hpp"

#include <cstddef>
#include <utility>
#include <vector>

namespace buildsight::geometry {

class UniformGridSpatialIndex {
public:
    UniformGridSpatialIndex(
        const Rectangle2D& bounds,
        std::size_t rows,
        std::size_t columns
    );

    void insert(const Rectangle2D& rectangle);

    [[nodiscard]] std::vector<std::size_t> query_candidates(
        const Rectangle2D& rectangle
    ) const;

    [[nodiscard]] std::vector<std::size_t> query_intersections(
        const Rectangle2D& rectangle
    ) const;

    void clear() noexcept;

    [[nodiscard]] std::size_t size() const noexcept;
    [[nodiscard]] std::size_t rows() const noexcept;
    [[nodiscard]] std::size_t columns() const noexcept;
    [[nodiscard]] const Rectangle2D& bounds() const noexcept;

private:
    struct CellRange {
        std::size_t minimum_row;
        std::size_t maximum_row;
        std::size_t minimum_column;
        std::size_t maximum_column;
    };

    [[nodiscard]] CellRange cell_range(
        const Rectangle2D& rectangle
    ) const;

    void validate_within_bounds(
        const Rectangle2D& rectangle
    ) const;

    Rectangle2D bounds_;
    std::size_t rows_;
    std::size_t columns_;
    double cell_width_;
    double cell_height_;

    std::vector<Rectangle2D> rectangles_;
    std::vector<std::vector<std::size_t>> cells_;
};

}  // namespace buildsight::geometry