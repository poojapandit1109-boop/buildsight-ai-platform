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

    // Collection bounds tests

    const Rectangle2D single_rectangles[] = {
        {{-2.0, -3.0}, {4.0, 5.0}}
    };

    const auto single_bounds = collection_bounds(single_rectangles, 1);

    expect_near("Single bounds minimum x", single_bounds.minimum.x, -2.0);
    expect_near("Single bounds minimum y", single_bounds.minimum.y, -3.0);
    expect_near("Single bounds maximum x", single_bounds.maximum.x, 4.0);
    expect_near("Single bounds maximum y", single_bounds.maximum.y, 5.0);

    const Rectangle2D rectangles[] = {
        {{-5.0, -4.0}, {-1.0, 2.0}},
        {{0.0, -2.0}, {8.0, 6.0}},
        {{-3.0, 1.0}, {2.0, 9.0}}
    };

    const auto bounds = collection_bounds(rectangles, 3);

    expect_near("Collection minimum x", bounds.minimum.x, -5.0);
    expect_near("Collection minimum y", bounds.minimum.y, -4.0);
    expect_near("Collection maximum x", bounds.maximum.x, 8.0);
    expect_near("Collection maximum y", bounds.maximum.y, 9.0);
    expect_near("Collection bounds width", bounds.width(), 13.0);
    expect_near("Collection bounds height", bounds.height(), 13.0);
    expect_near("Collection bounds area", bounds.area(), 169.0);

    const Rectangle2D identical[] = {
        {{1.0, 2.0}, {4.0, 6.0}},
        {{1.0, 2.0}, {4.0, 6.0}}
    };

    const auto identical_bounds = collection_bounds(identical, 2);

    expect_near("Identical rectangles width", identical_bounds.width(), 3.0);
    expect_near("Identical rectangles height", identical_bounds.height(), 4.0);

    expect_throws(
        "Collection bounds rejects empty collection",
        [&] {
            (void)collection_bounds(rectangles, 0);
        }
    );

    expect_throws(
        "Collection bounds rejects null pointer",
        [] {
            (void)collection_bounds(nullptr, 1);
        }
    );

    expect_throws(
        "Collection bounds rejects invalid rectangle",
        [] {
            const Rectangle2D invalid[] = {
                {{0.0, 0.0}, {5.0, 5.0}},
                {{2.0, 1.0}, {2.0, 4.0}}
            };

            (void)collection_bounds(invalid, 2);
        }
    );

    expect_throws(
        "Collection bounds rejects non-finite coordinates",
        [] {
            const Rectangle2D invalid[] = {
                {{0.0, 0.0}, {5.0, 5.0}},
                {{1.0, 1.0}, {
                    std::numeric_limits<double>::infinity(), 4.0
                }}
            };

            (void)collection_bounds(invalid, 2);
        }
    );
    // Point in rectangle tests

    const Rectangle2D query_rectangle{
        {0.0, 0.0},
        {10.0, 5.0}
    };

    expect_true(
        "Point inside rectangle",
        point_in_rectangle({5.0, 2.0}, query_rectangle)
    );

    expect_true(
        "Point outside rectangle",
        !point_in_rectangle({11.0, 2.0}, query_rectangle)
    );

    expect_true(
        "Point on minimum corner",
        point_in_rectangle({0.0, 0.0}, query_rectangle)
    );

    expect_true(
        "Point on maximum corner",
        point_in_rectangle({10.0, 5.0}, query_rectangle)
    );

    expect_true(
        "Point on rectangle edge",
        point_in_rectangle({5.0, 0.0}, query_rectangle)
    );

    expect_true(
        "Point outside lower boundary",
        !point_in_rectangle({5.0, -0.1}, query_rectangle)
    );

    expect_true(
        "Point outside upper boundary",
        !point_in_rectangle({5.0, 5.1}, query_rectangle)
    );

    expect_throws(
        "Point query rejects invalid point",
        [&] {
            (void)point_in_rectangle(
                {std::numeric_limits<double>::quiet_NaN(), 0.0},
                query_rectangle
            );
        }
    );

    expect_throws(
        "Point query rejects invalid rectangle",
        [] {
            (void)point_in_rectangle(
                {1.0, 1.0},
                {{0.0, 0.0}, {0.0, 5.0}}
            );
        }
    );
    // Rectangle intersection tests

    const Rectangle2D base_rectangle{
        {0.0, 0.0},
        {10.0, 5.0}
    };

    expect_true(
        "Overlapping rectangles intersect",
        rectangles_intersect(
            base_rectangle,
            {{5.0, 2.0}, {12.0, 8.0}}
        )
    );

    expect_true(
        "Horizontally separated rectangles",
        !rectangles_intersect(
            base_rectangle,
            {{11.0, 0.0}, {15.0, 5.0}}
        )
    );

    expect_true(
        "Vertically separated rectangles",
        !rectangles_intersect(
            base_rectangle,
            {{0.0, 6.0}, {10.0, 9.0}}
        )
    );

    expect_true(
        "Rectangles touching at edge",
        rectangles_intersect(
            base_rectangle,
            {{10.0, 0.0}, {15.0, 5.0}}
        )
    );

    expect_true(
        "Rectangles touching at corner",
        rectangles_intersect(
            base_rectangle,
            {{10.0, 5.0}, {15.0, 9.0}}
        )
    );

    expect_true(
        "Identical rectangles intersect",
        rectangles_intersect(base_rectangle, base_rectangle)
    );

    expect_true(
        "Contained rectangle intersects",
        rectangles_intersect(
            base_rectangle,
            {{2.0, 1.0}, {8.0, 4.0}}
        )
    );

    expect_true(
        "Intersection is symmetric",
        rectangles_intersect(
            {{5.0, 2.0}, {12.0, 8.0}},
            base_rectangle
        )
    );

    expect_true(
        "Negative coordinate rectangles intersect",
        rectangles_intersect(
            {{-10.0, -8.0}, {-2.0, -1.0}},
            {{-5.0, -4.0}, {1.0, 2.0}}
        )
    );

    expect_throws(
        "Intersection rejects invalid first rectangle",
        [&] {
            (void)rectangles_intersect(
                {{0.0, 0.0}, {0.0, 5.0}},
                base_rectangle
            );
        }
    );

    expect_throws(
        "Intersection rejects invalid second rectangle",
        [&] {
            (void)rectangles_intersect(
                base_rectangle,
                {{5.0, 5.0}, {1.0, 1.0}}
            );
        }
    );

    expect_throws(
        "Intersection rejects non-finite coordinates",
        [&] {
            (void)rectangles_intersect(
                base_rectangle,
                {
                    {0.0, 0.0},
                    {
                        std::numeric_limits<double>::infinity(),
                        5.0
                    }
                }
            );
        }
    );
    // Batch point query tests

    const Rectangle2D batch_rectangle{
        {0.0, 0.0},
        {10.0, 5.0}
    };

    const Point2D batch_points[] = {
        {5.0, 2.0},
        {0.0, 0.0},
        {10.0, 5.0},
        {11.0, 2.0}
    };

    bool batch_results[4] = {};

    point_in_rectangle_batch(
        batch_points, batch_rectangle, batch_results, 4
    );

    expect_true("Batch interior point", batch_results[0]);
    expect_true("Batch minimum corner", batch_results[1]);
    expect_true("Batch maximum corner", batch_results[2]);
    expect_true("Batch exterior point", !batch_results[3]);

    expect_true(
        "Batch accepts empty input",
        (point_in_rectangle_batch(
            nullptr, batch_rectangle, nullptr, 0
        ), true)
    );

    expect_throws(
        "Batch rejects null points",
        [&] {
            (void)point_in_rectangle_batch(
                nullptr, batch_rectangle, batch_results, 1
            );
        }
    );

    expect_throws(
        "Batch rejects null results",
        [&] {
            (void)point_in_rectangle_batch(
                batch_points, batch_rectangle, nullptr, 1
            );
        }
    );

    expect_throws(
        "Batch rejects invalid rectangle",
        [&] {
            (void)point_in_rectangle_batch(
                batch_points,
                {{0.0, 0.0}, {0.0, 5.0}},
                batch_results,
                1
            );
        }
    );

    const Point2D invalid_batch[] = {
        {5.0, 2.0},
        {std::numeric_limits<double>::quiet_NaN(), 0.0}
    };

    bool unchanged_results[] = {false, true};

    expect_throws(
        "Batch rejects invalid later point",
        [&] {
            (void)point_in_rectangle_batch(
                invalid_batch,
                batch_rectangle,
                unchanged_results,
                2
            );
        }
    );

    expect_true(
        "Batch failure leaves results unchanged",
        !unchanged_results[0] && unchanged_results[1]
    );
    std::cout << "\n====================================\n";
    std::cout << "Passed: " << tests_passed << '\n';
    std::cout << "Failed: " << tests_failed << '\n';
    std::cout << "====================================\n";

    return tests_failed == 0 ? 0 : 1;
}