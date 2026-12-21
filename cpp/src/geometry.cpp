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
Rectangle2D collection_bounds(
    const Rectangle2D* rectangles,
    std::size_t count
) {
    if (rectangles == nullptr || count == 0) {
        throw std::invalid_argument(
            "Collection bounds requires a non-empty rectangle collection."
        );
    }

    rectangles[0].validate();
    Rectangle2D bounds = rectangles[0];

    for (std::size_t index = 1; index < count; ++index) {
        rectangles[index].validate();

        const Rectangle2D& rectangle = rectangles[index];

        if (rectangle.minimum.x < bounds.minimum.x) {
            bounds.minimum.x = rectangle.minimum.x;
        }

        if (rectangle.minimum.y < bounds.minimum.y) {
            bounds.minimum.y = rectangle.minimum.y;
        }

        if (rectangle.maximum.x > bounds.maximum.x) {
            bounds.maximum.x = rectangle.maximum.x;
        }

        if (rectangle.maximum.y > bounds.maximum.y) {
            bounds.maximum.y = rectangle.maximum.y;
        }
    }

    return bounds;
}
bool point_in_rectangle(
    const Point2D& point,
    const Rectangle2D& rectangle
) {
    point.validate();
    rectangle.validate();

    return point.x >= rectangle.minimum.x &&
           point.x <= rectangle.maximum.x &&
           point.y >= rectangle.minimum.y &&
           point.y <= rectangle.maximum.y;
}
bool rectangles_intersect(
    const Rectangle2D& first,
    const Rectangle2D& second
) {
    first.validate();
    second.validate();

    return first.minimum.x <= second.maximum.x &&
           first.maximum.x >= second.minimum.x &&
           first.minimum.y <= second.maximum.y &&
           first.maximum.y >= second.minimum.y;
}
void point_in_rectangle_batch(
    const Point2D* points,
    const Rectangle2D& rectangle,
    bool* results,
    std::size_t count
) {
    if (count == 0) {
        return;
    }

    if (points == nullptr || results == nullptr) {
        throw std::invalid_argument(
            "Batch point query requires non-null pointers."
        );
    }

    rectangle.validate();

    // Validate every input before writing any results.
    for (std::size_t i = 0; i < count; ++i) {
        points[i].validate();
    }

    for (std::size_t i = 0; i < count; ++i) {
        results[i] = point_in_rectangle(points[i], rectangle);
    }
}
}  // namespace buildsight::geometry
