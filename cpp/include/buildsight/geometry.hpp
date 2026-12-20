#pragma once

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

}  // namespace buildsight::geometry