#include "buildsight/spatial_index.hpp"

#include <iostream>
#include <random>
#include <stdexcept>
#include <string>
#include <vector>

using namespace buildsight::geometry;

namespace {

int tests_passed = 0;
int tests_failed = 0;

void expect_true(const std::string& name, bool condition) {
    if (condition) {
        ++tests_passed;
        std::cout << "[PASS] " << name << '\n';
    } else {
        ++tests_failed;
        std::cerr << "[FAIL] " << name << '\n';
    }
}

void expect_indices(
    const std::string& name,
    const std::vector<std::size_t>& actual,
    const std::vector<std::size_t>& expected
) {
    expect_true(name, actual == expected);
}

template <typename Function>
void expect_throws(const std::string& name, Function operation) {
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
    std::cout << "\n=== BUILDSIGHT UNIFORM GRID SPATIAL INDEX TESTS ===\n\n";

    const Rectangle2D bounds{{0.0, 0.0}, {100.0, 100.0}};

    UniformGridSpatialIndex index(bounds, 10, 10);

    expect_true("Stores grid row count", index.rows() == 10);
    expect_true("Stores grid column count", index.columns() == 10);
    expect_true("Starts empty", index.size() == 0);
    expect_true(
        "Preserves grid bounds",
        index.bounds().minimum.x == 0.0 &&
        index.bounds().maximum.x == 100.0
    );

    expect_throws("Rejects zero rows", [&] {
        UniformGridSpatialIndex invalid(bounds, 0, 10);
    });

    expect_throws("Rejects zero columns", [&] {
        UniformGridSpatialIndex invalid(bounds, 10, 0);
    });

    expect_throws("Rejects excessive grid cell count", [&] {
        UniformGridSpatialIndex invalid(bounds, 1001, 1000);
    });

    expect_throws("Rejects invalid grid bounds", [] {
        UniformGridSpatialIndex invalid(
            {{0.0, 0.0}, {0.0, 100.0}}, 10, 10
        );
    });

    expect_indices(
        "Empty index returns no candidates",
        index.query_candidates({{1.0, 1.0}, {5.0, 5.0}}),
        {}
    );

    expect_indices(
        "Empty index returns no intersections",
        index.query_intersections({{1.0, 1.0}, {5.0, 5.0}}),
        {}
    );

    const Rectangle2D first{{1.0, 1.0}, {9.0, 9.0}};
    const Rectangle2D second{{11.0, 11.0}, {19.0, 19.0}};
    const Rectangle2D third{{9.0, 2.0}, {12.0, 7.0}};

    index.insert(first);
    index.insert(second);
    index.insert(third);

    expect_true("Tracks inserted rectangle count", index.size() == 3);

    expect_indices(
        "Returns sorted unique candidates",
        index.query_candidates({{8.0, 3.0}, {13.0, 8.0}}),
        {0, 2}
    );

    expect_indices(
        "Filters candidates using exact intersection",
        index.query_intersections({{8.0, 3.0}, {10.0, 8.0}}),
        {0, 2}
    );

    expect_indices(
        "Returns empty results for distant query",
        index.query_intersections({{40.0, 40.0}, {45.0, 45.0}}),
        {}
    );

    const Rectangle2D boundary_bounds{{0.0, 0.0}, {100.0, 100.0}};
    UniformGridSpatialIndex boundary_index(boundary_bounds, 10, 10);

    boundary_index.insert({{0.0, 0.0}, {10.0, 10.0}});
    boundary_index.insert({{10.0, 2.0}, {15.0, 8.0}});

    expect_indices(
        "Detects rectangles touching at cell boundary",
        boundary_index.query_intersections({{10.0, 3.0}, {11.0, 4.0}}),
        {0, 1}
    );

    expect_indices(
        "Deduplicates candidates spanning multiple cells",
        boundary_index.query_candidates({{5.0, 5.0}, {15.0, 9.0}}),
        {0, 1}
    );

    expect_throws("Rejects rectangle outside grid bounds", [&] {
        index.insert({{-1.0, 1.0}, {5.0, 5.0}});
    });

    expect_throws("Rejects query outside grid bounds", [&] {
        (void)index.query_candidates({{1.0, 1.0}, {101.0, 5.0}});
    });

    expect_throws("Rejects invalid inserted rectangle", [&] {
        index.insert({{5.0, 5.0}, {5.0, 10.0}});
    });

    expect_true(
        "Invalid insertion leaves index size unchanged",
        index.size() == 3
    );

    index.clear();

    expect_true("Clear resets rectangle count", index.size() == 0);

    expect_indices(
        "Clear removes all candidates",
        index.query_candidates({{1.0, 1.0}, {20.0, 20.0}}),
        {}
    );

    index.insert({{2.0, 2.0}, {4.0, 4.0}});

    expect_indices(
        "Index supports insertion after clear",
        index.query_intersections({{3.0, 3.0}, {5.0, 5.0}}),
        {0}
    );

    {
        UniformGridSpatialIndex random_index(bounds, 10, 10);
        std::vector<Rectangle2D> reference_rectangles;

        std::mt19937 generator(20261221);
        std::uniform_real_distribution<double> position(0.0, 90.0);
        std::uniform_real_distribution<double> extent(0.1, 10.0);

        for (std::size_t i = 0; i < 200; ++i) {
            const double x = position(generator);
            const double y = position(generator);

            const Rectangle2D rectangle{
                {x, y},
                {x + extent(generator), y + extent(generator)}
            };

            random_index.insert(rectangle);
            reference_rectangles.push_back(rectangle);
        }

        bool all_queries_match = true;
        bool all_candidates_are_valid = true;

        for (std::size_t query_number = 0; query_number < 200; ++query_number) {
            const double x = position(generator);
            const double y = position(generator);

            const Rectangle2D query{
                {x, y},
                {x + extent(generator), y + extent(generator)}
            };

            std::vector<std::size_t> expected;

            for (std::size_t i = 0; i < reference_rectangles.size(); ++i) {
                if (rectangles_intersect(reference_rectangles[i], query)) {
                    expected.push_back(i);
                }
            }

            const auto actual = random_index.query_intersections(query);

            if (actual != expected) {
                all_queries_match = false;
                break;
            }

            const auto candidates = random_index.query_candidates(query);

            for (const std::size_t candidate : candidates) {
                if (candidate >= reference_rectangles.size()) {
                    all_candidates_are_valid = false;
                    break;
                }
            }

            if (!all_candidates_are_valid) {
                break;
            }
        }

        expect_true(
            "Randomized queries match brute-force intersections",
            all_queries_match
        );

        expect_true(
            "Randomized candidate indices remain valid",
            all_candidates_are_valid
        );
    }
    std::cout << "\n============================================\n";
    std::cout << "Passed: " << tests_passed << '\n';
    std::cout << "Failed: " << tests_failed << '\n';
    std::cout << "============================================\n";

    return tests_failed == 0 ? 0 : 1;
}