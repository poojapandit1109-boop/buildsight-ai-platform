#include "buildsight/geometry_c.h"

#include <cmath>
#include <iostream>
#include <stdexcept>
#include <string>

namespace {

int passed = 0;
int failed = 0;

void check(
    const std::string& name,
    bool condition
) {
    if (condition) {
        ++passed;
        std::cout << "[PASS] " << name << '\n';
    } else {
        ++failed;
        std::cout << "[FAIL] " << name << '\n';
    }
}

bool approximately_equal(
    double actual,
    double expected
) {
    return std::abs(actual - expected) < 1e-9;
}

}  // namespace

int main() {
    std::cout << "\n=== BUILDSIGHT C API TESTS ===\n\n";

    const BSPoint2D first{0.0, 0.0};
    const BSPoint2D second{3.0, 4.0};

    double result = -1.0;

    BSGeometryStatus status = bs_geometry_distance(
        &first,
        &second,
        &result
    );

    check(
        "Calculates point distance",
        status == BS_GEOMETRY_OK &&
        approximately_equal(result, 5.0)
    );

    status = bs_geometry_distance(
        nullptr,
        &second,
        &result
    );

    check(
        "Rejects null point pointer",
        status == BS_GEOMETRY_INVALID_ARGUMENT
    );

    status = bs_geometry_distance(
        &first,
        &second,
        nullptr
    );

    check(
        "Rejects null result pointer",
        status == BS_GEOMETRY_INVALID_ARGUMENT
    );

    const BSPoint2D invalid_point{NAN, 0.0};

    status = bs_geometry_distance(
        &invalid_point,
        &second,
        &result
    );

    check(
        "Translates invalid point exception",
        status == BS_GEOMETRY_INVALID_ARGUMENT
    );

    const BSLineSegment2D segment{
        {0.0, 0.0},
        {3.0, 4.0}
    };

    status = bs_line_segment_length(
        &segment,
        &result
    );

    check(
        "Calculates line segment length",
        status == BS_GEOMETRY_OK &&
        approximately_equal(result, 5.0)
    );

    const BSLineSegment2D invalid_segment{
        {2.0, 2.0},
        {2.0, 2.0}
    };

    status = bs_line_segment_length(
        &invalid_segment,
        &result
    );

    check(
        "Rejects zero-length segment",
        status == BS_GEOMETRY_INVALID_ARGUMENT
    );

    const BSRectangle2D rectangle{
        {0.0, 0.0},
        {10.0, 5.0}
    };

    status = bs_rectangle_area(
        &rectangle,
        &result
    );

    check(
        "Calculates rectangle area",
        status == BS_GEOMETRY_OK &&
        approximately_equal(result, 50.0)
    );

    status = bs_rectangle_perimeter(
        &rectangle,
        &result
    );

    check(
        "Calculates rectangle perimeter",
        status == BS_GEOMETRY_OK &&
        approximately_equal(result, 30.0)
    );

    const BSRectangle2D invalid_rectangle{
        {0.0, 0.0},
        {0.0, 5.0}
    };

    status = bs_rectangle_area(
        &invalid_rectangle,
        &result
    );

    check(
        "Rejects invalid rectangle",
        status == BS_GEOMETRY_INVALID_ARGUMENT
    );

    status = bs_rectangle_area(
        nullptr,
        &result
    );

    check(
        "Rejects null rectangle pointer",
        status == BS_GEOMETRY_INVALID_ARGUMENT
    );

    // Batch distance tests.
    const BSPoint2D first_points[]{
        {0.0, 0.0},
        {1.0, 1.0},
        {-3.0, 4.0}
    };

    const BSPoint2D second_points[]{
        {3.0, 4.0},
        {4.0, 5.0},
        {0.0, 4.0}
    };

    double distance_results[]{-1.0, -1.0, -1.0};

    status = bs_geometry_distance_batch(
        first_points,
        second_points,
        distance_results,
        3
    );

    check(
        "Calculates multiple point distances",
        status == BS_GEOMETRY_OK &&
        approximately_equal(distance_results[0], 5.0) &&
        approximately_equal(distance_results[1], 5.0) &&
        approximately_equal(distance_results[2], 3.0)
    );

    // Batch segment tests.
    const BSLineSegment2D segments[]{
        {{0.0, 0.0}, {3.0, 4.0}},
        {{0.0, 0.0}, {5.0, 12.0}}
    };

    double segment_results[]{-1.0, -1.0};

    status = bs_line_segment_length_batch(
        segments,
        segment_results,
        2
    );

    check(
        "Calculates multiple segment lengths",
        status == BS_GEOMETRY_OK &&
        approximately_equal(segment_results[0], 5.0) &&
        approximately_equal(segment_results[1], 13.0)
    );

    // Batch rectangle tests.
    const BSRectangle2D rectangles[]{
        {{0.0, 0.0}, {10.0, 5.0}},
        {{-2.0, -3.0}, {2.0, 3.0}}
    };

    double area_results[]{-1.0, -1.0};

    status = bs_rectangle_area_batch(
        rectangles,
        area_results,
        2
    );

    check(
        "Calculates multiple rectangle areas",
        status == BS_GEOMETRY_OK &&
        approximately_equal(area_results[0], 50.0) &&
        approximately_equal(area_results[1], 24.0)
    );

    double perimeter_results[]{-1.0, -1.0};

    status = bs_rectangle_perimeter_batch(
        rectangles,
        perimeter_results,
        2
    );

    check(
        "Calculates multiple rectangle perimeters",
        status == BS_GEOMETRY_OK &&
        approximately_equal(perimeter_results[0], 30.0) &&
        approximately_equal(perimeter_results[1], 20.0)
    );

    // Empty batches must succeed without dereferencing pointers.
    status = bs_geometry_distance_batch(
        nullptr,
        nullptr,
        nullptr,
        0
    );

    check(
        "Accepts empty distance batch",
        status == BS_GEOMETRY_OK
    );

    status = bs_line_segment_length_batch(
        nullptr,
        nullptr,
        0
    );

    check(
        "Accepts empty segment batch",
        status == BS_GEOMETRY_OK
    );

    status = bs_rectangle_area_batch(
        nullptr,
        nullptr,
        0
    );

    check(
        "Accepts empty rectangle area batch",
        status == BS_GEOMETRY_OK
    );

    status = bs_rectangle_perimeter_batch(
        nullptr,
        nullptr,
        0
    );

    check(
        "Accepts empty rectangle perimeter batch",
        status == BS_GEOMETRY_OK
    );

    // Non-empty batches must reject null pointers.
    status = bs_geometry_distance_batch(
        nullptr,
        second_points,
        distance_results,
        2
    );

    check(
        "Rejects null first distance batch pointer",
        status == BS_GEOMETRY_INVALID_ARGUMENT
    );

    status = bs_geometry_distance_batch(
        first_points,
        nullptr,
        distance_results,
        2
    );

    check(
        "Rejects null second distance batch pointer",
        status == BS_GEOMETRY_INVALID_ARGUMENT
    );

    status = bs_geometry_distance_batch(
        first_points,
        second_points,
        nullptr,
        2
    );

    check(
        "Rejects null distance batch output pointer",
        status == BS_GEOMETRY_INVALID_ARGUMENT
    );

    status = bs_line_segment_length_batch(
        nullptr,
        segment_results,
        2
    );

    check(
        "Rejects null segment batch input pointer",
        status == BS_GEOMETRY_INVALID_ARGUMENT
    );

    status = bs_line_segment_length_batch(
        segments,
        nullptr,
        2
    );

    check(
        "Rejects null segment batch output pointer",
        status == BS_GEOMETRY_INVALID_ARGUMENT
    );

    status = bs_rectangle_area_batch(
        nullptr,
        area_results,
        2
    );

    check(
        "Rejects null rectangle batch input pointer",
        status == BS_GEOMETRY_INVALID_ARGUMENT
    );

    status = bs_rectangle_area_batch(
        rectangles,
        nullptr,
        2
    );

    check(
        "Rejects null rectangle area output pointer",
        status == BS_GEOMETRY_INVALID_ARGUMENT
    );

    status = bs_rectangle_perimeter_batch(
        nullptr,
        perimeter_results,
        2
    );

    check(
        "Rejects null rectangle perimeter input pointer",
        status == BS_GEOMETRY_INVALID_ARGUMENT
    );

    status = bs_rectangle_perimeter_batch(
        rectangles,
        nullptr,
        2
    );

    check(
        "Rejects null rectangle perimeter output pointer",
        status == BS_GEOMETRY_INVALID_ARGUMENT
    );

    // Invalid values at later positions must not partially modify output.
    const BSPoint2D invalid_distance_points[]{
        {0.0, 0.0},
        {NAN, 0.0}
    };

    const BSPoint2D valid_distance_points[]{
        {3.0, 4.0},
        {3.0, 4.0}
    };

    double atomic_distance_results[]{-101.0, -102.0};

    status = bs_geometry_distance_batch(
        invalid_distance_points,
        valid_distance_points,
        atomic_distance_results,
        2
    );

    check(
        "Distance batch rejects invalid later input atomically",
        status == BS_GEOMETRY_INVALID_ARGUMENT &&
        atomic_distance_results[0] == -101.0 &&
        atomic_distance_results[1] == -102.0
    );

    const BSLineSegment2D invalid_segments[]{
        {{0.0, 0.0}, {3.0, 4.0}},
        {{2.0, 2.0}, {2.0, 2.0}}
    };

    double atomic_segment_results[]{-201.0, -202.0};

    status = bs_line_segment_length_batch(
        invalid_segments,
        atomic_segment_results,
        2
    );

    check(
        "Segment batch rejects invalid later input atomically",
        status == BS_GEOMETRY_INVALID_ARGUMENT &&
        atomic_segment_results[0] == -201.0 &&
        atomic_segment_results[1] == -202.0
    );

    const BSRectangle2D invalid_rectangles[]{
        {{0.0, 0.0}, {10.0, 5.0}},
        {{0.0, 0.0}, {0.0, 5.0}}
    };

    double atomic_area_results[]{-301.0, -302.0};

    status = bs_rectangle_area_batch(
        invalid_rectangles,
        atomic_area_results,
        2
    );

    check(
        "Rectangle area batch rejects invalid later input atomically",
        status == BS_GEOMETRY_INVALID_ARGUMENT &&
        atomic_area_results[0] == -301.0 &&
        atomic_area_results[1] == -302.0
    );

    double atomic_perimeter_results[]{-401.0, -402.0};

    status = bs_rectangle_perimeter_batch(
        invalid_rectangles,
        atomic_perimeter_results,
        2
    );

    check(
        "Rectangle perimeter batch rejects invalid later input atomically",
        status == BS_GEOMETRY_INVALID_ARGUMENT &&
        atomic_perimeter_results[0] == -401.0 &&
        atomic_perimeter_results[1] == -402.0
    );

    std::cout << "\n====================================\n";
    std::cout << "Passed: " << passed << '\n';
    std::cout << "Failed: " << failed << '\n';
    std::cout << "====================================\n";

    return failed == 0 ? 0 : 1;
}
