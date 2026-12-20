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


void distance_batch(
    const Point2D* first,
    const Point2D* second,
    double* results,
    std::size_t count
) {
    if (count == 0) {
        return;
    }

    if (first == nullptr || second == nullptr || results == nullptr) {
        throw std::invalid_argument(
            "Batch distance received a null pointer."
        );
    }

    // Validate the entire batch before writing any results.
    for (std::size_t index = 0; index < count; ++index) {
        first[index].validate();
        second[index].validate();
    }

    for (std::size_t index = 0; index < count; ++index) {
        results[index] = std::hypot(
            second[index].x - first[index].x,
            second[index].y - first[index].y
        );
    }
}

void segment_length_batch(
    const LineSegment2D* segments,
    double* results,
    std::size_t count
) {
    if (count == 0) {
        return;
    }

    if (segments == nullptr || results == nullptr) {
        throw std::invalid_argument(
            "Batch segment length received a null pointer."
        );
    }

    // Validate the entire batch before writing any results.
    for (std::size_t index = 0; index < count; ++index) {
        segments[index].validate();
    }

    for (std::size_t index = 0; index < count; ++index) {
        results[index] = std::hypot(
            segments[index].end.x - segments[index].start.x,
            segments[index].end.y - segments[index].start.y
        );
    }
}

void rectangle_area_batch(
    const Rectangle2D* rectangles,
    double* results,
    std::size_t count
) {
    if (count == 0) {
        return;
    }

    if (rectangles == nullptr || results == nullptr) {
        throw std::invalid_argument(
            "Batch rectangle area received a null pointer."
        );
    }

    // Validate the entire batch before writing any results.
    for (std::size_t index = 0; index < count; ++index) {
        rectangles[index].validate();
    }

    for (std::size_t index = 0; index < count; ++index) {
        const double width =
            rectangles[index].maximum.x -
            rectangles[index].minimum.x;

        const double height =
            rectangles[index].maximum.y -
            rectangles[index].minimum.y;

        results[index] = width * height;
    }
}

void rectangle_perimeter_batch(
    const Rectangle2D* rectangles,
    double* results,
    std::size_t count
) {
    if (count == 0) {
        return;
    }

    if (rectangles == nullptr || results == nullptr) {
        throw std::invalid_argument(
            "Batch rectangle perimeter received a null pointer."
        );
    }

    // Validate the entire batch before writing any results.
    for (std::size_t index = 0; index < count; ++index) {
        rectangles[index].validate();
    }

    for (std::size_t index = 0; index < count; ++index) {
        const double width =
            rectangles[index].maximum.x -
            rectangles[index].minimum.x;

        const double height =
            rectangles[index].maximum.y -
            rectangles[index].minimum.y;

        results[index] = 2.0 * (width + height);
    }
}
}  // namespace buildsight::geometry
