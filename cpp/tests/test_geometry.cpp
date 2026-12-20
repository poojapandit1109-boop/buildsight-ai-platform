#include "buildsight/geometry.hpp"

#include <cmath>
#include <iostream>
#include <limits>
#include <stdexcept>
#include <string>

using namespace buildsight::geometry;

namespace {

int tests_passed = 0;
int tests_failed = 0;

void expect_true(
    const std::string& name,
    bool condition
) {
    if (condition) {
        ++tests_passed;
        std::cout << "[PASS] " << name << '\n';
    } else {
        ++tests_failed;
        std::cerr << "[FAIL] " << name << '\n';
    }
}

void expect_near(
    const std::string& name,
    double actual,
    double expected,
    double tolerance = 1e-9
) {
    expect_true(
        name,
        std::isfinite(actual) &&
        std::abs(actual - expected) <= tolerance
    );
}

template <typename Function>
void expect_throws(
    const std::string& name,
    Function operation
) {
    try {
        operation();
        expect_true(name, false);
    } catch (const std::invalid_argument&) {
        expect_true(name, true);
    } catch (...) {
        expect_true(name, false);
    }
}

}  // namespace

int main() {
    std::cout << "\n=== BUILDSIGHT C++ GEOMETRY TESTS ===\n\n";

    // Point validation
    Point2D valid_point{10.0, 20.0};
    expect_true(
        "Accepts valid point",
        (valid_point.validate(), true)
    );

    Point2D maximum_point{
        coordinate_limit,
        -coordinate_limit
    };

    expect_true(
        "Accepts coordinates at supported boundary",
        (maximum_point.validate(), true)
    );

    expect_throws(
        "Rejects NaN coordinates",
        [] {
            Point2D{
                std::numeric_limits<double>::quiet_NaN(),
                0.0
            }.validate();
        }
    );

    expect_throws(
        "Rejects infinite coordinates",
        [] {
            Point2D{
                0.0,
                std::numeric_limits<double>::infinity()
            }.validate();
        }
    );

    expect_throws(
        "Rejects coordinates beyond supported limit",
        [] {
            Point2D{
                coordinate_limit + 1.0,
                0.0
            }.validate();
        }
    );

    // Distance
    expect_near(
        "Calculates 3-4-5 point distance",
        distance({0.0, 0.0}, {3.0, 4.0}),
        5.0
    );

    expect_near(
        "Calculates distance symmetrically",
        distance({3.0, 4.0}, {0.0, 0.0}),
        5.0
    );

    expect_throws(
        "Distance rejects invalid point",
        [] {
            (void)distance(
                {0.0, 0.0},
                {
                    std::numeric_limits<double>::infinity(),
                    0.0
                }
            );
        }
    );

    // Line segment
    LineSegment2D segment{
        {0.0, 0.0},
        {3.0, 4.0}
    };

    expect_near(
        "Calculates line segment length",
        segment.length(),
        5.0
    );

    expect_throws(
        "Rejects zero-length line segment",
        [] {
            LineSegment2D{
                {5.0, 5.0},
                {5.0, 5.0}
            }.validate();
        }
    );

    // Rectangle
    Rectangle2D rectangle{
        {0.0, 0.0},
        {10.0, 5.0}
    };

    expect_true(
        "Accepts valid rectangle",
        (rectangle.validate(), true)
    );

    expect_near(
        "Calculates rectangle width",
        rectangle.width(),
        10.0
    );

    expect_near(
        "Calculates rectangle height",
        rectangle.height(),
        5.0
    );

    expect_near(
        "Calculates rectangle area",
        rectangle.area(),
        50.0
    );

    expect_near(
        "Calculates rectangle perimeter",
        rectangle.perimeter(),
        30.0
    );

    expect_throws(
        "Rejects zero-width rectangle",
        [] {
            Rectangle2D{
                {2.0, 0.0},
                {2.0, 5.0}
            }.validate();
        }
    );

    expect_throws(
        "Rejects inverted rectangle",
        [] {
            Rectangle2D{
                {10.0, 10.0},
                {0.0, 0.0}
            }.validate();
        }
    );

    expect_throws(
        "Rejects rectangle with invalid coordinates",
        [] {
            Rectangle2D{
                {0.0, 0.0},
                {
                    std::numeric_limits<double>::quiet_NaN(),
                    5.0
                }
            }.validate();
        }
    );

    std::cout << "\n====================================\n";
    std::cout << "Passed: " << tests_passed << '\n';
    std::cout << "Failed: " << tests_failed << '\n';
    std::cout << "====================================\n";

    return tests_failed == 0 ? 0 : 1;
}