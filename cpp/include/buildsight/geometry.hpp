#pragma once

#include <cstddef>
#include <stdexcept>

namespace buildsight::geometry {

constexpr double coordinate_limit = 1'000'000.0;

struct Point2D {
    double x;
    double y;

    void validate() const;
};

struct LineSegment2D {
    Point2D start;
    Point2D end;

    void validate() const;
    [[nodiscard]] double length() const;
};

struct Rectangle2D {
    Point2D minimum;
    Point2D maximum;

    void validate() const;
    [[nodiscard]] double width() const;
    [[nodiscard]] double height() const;
    [[nodiscard]] double area() const;
    [[nodiscard]] double perimeter() const;
};

[[nodiscard]] double distance(
    const Point2D& first,
    const Point2D& second
);

[[nodiscard]] bool point_in_rectangle(
    const Point2D& point,
    const Rectangle2D& rectangle
);
[[nodiscard]] bool rectangles_intersect(
    const Rectangle2D& first,
    const Rectangle2D& second
);
void point_in_rectangle_batch(
    const Point2D* points,
    const Rectangle2D& rectangle,
    bool* results,
    std::size_t count
);
void distance_batch(
    const Point2D* first,
    const Point2D* second,
    double* results,
    std::size_t count
);

void segment_length_batch(
    const LineSegment2D* segments,
    double* results,
    std::size_t count
);

void rectangle_area_batch(
    const Rectangle2D* rectangles,
    double* results,
    std::size_t count
);

void rectangle_perimeter_batch(
    const Rectangle2D* rectangles,
    double* results,
    std::size_t count
);

[[nodiscard]] Rectangle2D collection_bounds(
    const Rectangle2D* rectangles,
    std::size_t count
);
}  // namespace buildsight::geometry
