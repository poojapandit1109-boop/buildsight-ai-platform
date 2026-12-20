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

    std::cout << "\n====================================\n";
    std::cout << "Passed: " << passed << '\n';
    std::cout << "Failed: " << failed << '\n';
    std::cout << "====================================\n";

    return failed == 0 ? 0 : 1;
}
