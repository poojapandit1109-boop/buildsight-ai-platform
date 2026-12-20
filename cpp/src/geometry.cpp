#include "buildsight/geometry.hpp"

#include <cmath>
#include <stdexcept>

namespace buildsight::geometry {

void Point2D::validate() const {
    if (!std::isfinite(x) || !std::isfinite(y)) {
        throw std::invalid_argument(
            "Point coordinates must be finite."
        );
    }

    if (std::abs(x) > coordinate_limit ||
        std::abs(y) > coordinate_limit) {
        throw std::invalid_argument(
            "Point coordinates exceed the supported limit."
        );
    }
}

void LineSegment2D::validate() const {
    start.validate();
    end.validate();

    if (start.x == end.x && start.y == end.y) {
        throw std::invalid_argument(
            "Line segment must have non-zero length."
        );
    }
}

double LineSegment2D::length() const {
    validate();
    return distance(start, end);
}

void Rectangle2D::validate() const {
    minimum.validate();
    maximum.validate();

    if (maximum.x <= minimum.x ||
        maximum.y <= minimum.y) {
        throw std::invalid_argument(
            "Rectangle maximum must exceed minimum coordinates."
        );
    }
}

double Rectangle2D::width() const {
    validate();
    return maximum.x - minimum.x;
}

double Rectangle2D::height() const {
    validate();
    return maximum.y - minimum.y;
}

double Rectangle2D::area() const {
    validate();
    return width() * height();
}

double Rectangle2D::perimeter() const {
    validate();
    return 2.0 * (width() + height());
}

double distance(
    const Point2D& first,
    const Point2D& second
) {
    first.validate();
    second.validate();

    return std::hypot(
        second.x - first.x,
        second.y - first.y
    );
}

}  // namespace buildsight::geometry