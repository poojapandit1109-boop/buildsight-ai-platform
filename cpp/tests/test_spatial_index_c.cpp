#include "buildsight/geometry_c.h"

#include <array>
#include <iostream>
#include <string>

namespace {

int passed = 0;
int failed = 0;

void check(const std::string& name, bool condition) {
    if (condition) {
        ++passed;
        std::cout << "[PASS] " << name << '\n';
    } else {
        ++failed;
        std::cout << "[FAIL] " << name << '\n';
    }
}

BSRectangle2D rectangle(
    double min_x,
    double min_y,
    double max_x,
    double max_y
) {
    return {
        {min_x, min_y},
        {max_x, max_y}
    };
}

}  // namespace

int main() {
    std::cout << "\n=== BUILDSIGHT SPATIAL C API TESTS ===\n\n";

    const BSRectangle2D bounds = rectangle(0, 0, 100, 100);
    const BSRectangle2D first = rectangle(10, 10, 20, 20);
    const BSRectangle2D second = rectangle(15, 15, 25, 25);
    const BSRectangle2D distant = rectangle(70, 70, 80, 80);
    const BSRectangle2D query = rectangle(18, 18, 22, 22);

    BSSpatialIndex* index = nullptr;

    auto status = bs_spatial_index_create(
        &bounds, 10, 10, &index
    );

    check(
        "Creates spatial index",
        status == BS_GEOMETRY_OK && index != nullptr
    );

    check(
        "Rejects null bounds",
        bs_spatial_index_create(
            nullptr, 10, 10, &index
        ) == BS_GEOMETRY_INVALID_ARGUMENT
    );

    check(
        "Rejects null creation output",
        bs_spatial_index_create(
            &bounds, 10, 10, nullptr
        ) == BS_GEOMETRY_INVALID_ARGUMENT
    );

    BSSpatialIndex* invalid_index = nullptr;

    status = bs_spatial_index_create(
        &bounds, 0, 10, &invalid_index
    );

    check(
        "Rejects zero grid rows",
        status == BS_GEOMETRY_INVALID_ARGUMENT &&
        invalid_index == nullptr
    );

    size_t count = 999;

    status = bs_spatial_index_size(index, &count);

    check(
        "New index starts empty",
        status == BS_GEOMETRY_OK && count == 0
    );

    check(
        "Rejects null size handle",
        bs_spatial_index_size(nullptr, &count) ==
            BS_GEOMETRY_INVALID_ARGUMENT
    );

    check(
        "Rejects null size output",
        bs_spatial_index_size(index, nullptr) ==
            BS_GEOMETRY_INVALID_ARGUMENT
    );

    check(
        "Rejects null insertion handle",
        bs_spatial_index_insert(nullptr, &first) ==
            BS_GEOMETRY_INVALID_ARGUMENT
    );

    check(
        "Rejects null insertion rectangle",
        bs_spatial_index_insert(index, nullptr) ==
            BS_GEOMETRY_INVALID_ARGUMENT
    );

    status = bs_spatial_index_insert(index, &first);
    const bool inserted_first = status == BS_GEOMETRY_OK;

    status = bs_spatial_index_insert(index, &second);
    const bool inserted_second = status == BS_GEOMETRY_OK;

    status = bs_spatial_index_insert(index, &distant);
    const bool inserted_distant = status == BS_GEOMETRY_OK;

    check(
        "Inserts valid rectangles",
        inserted_first && inserted_second && inserted_distant
    );

    status = bs_spatial_index_size(index, &count);

    check(
        "Reports inserted rectangle count",
        status == BS_GEOMETRY_OK && count == 3
    );

    const BSRectangle2D outside = rectangle(101, 101, 110, 110);

    check(
        "Rejects rectangle outside grid bounds",
        bs_spatial_index_insert(index, &outside) ==
            BS_GEOMETRY_INVALID_ARGUMENT
    );

    size_t required = 999;

    status = bs_spatial_index_query_intersections(
        index, &query, nullptr, 0, &required
    );

    check(
        "Intersection query reports required capacity",
        status == BS_GEOMETRY_INVALID_ARGUMENT &&
        required == 2
    );

    std::array<size_t, 2> intersections{999, 999};

    status = bs_spatial_index_query_intersections(
        index,
        &query,
        intersections.data(),
        intersections.size(),
        &required
    );

    check(
        "Returns exact intersection indices",
        status == BS_GEOMETRY_OK &&
        required == 2 &&
        intersections[0] == 0 &&
        intersections[1] == 1
    );

    std::array<size_t, 1> insufficient{777};

    status = bs_spatial_index_query_intersections(
        index,
        &query,
        insufficient.data(),
        insufficient.size(),
        &required
    );

    check(
        "Insufficient buffer does not partially write",
        status == BS_GEOMETRY_INVALID_ARGUMENT &&
        required == 2 &&
        insufficient[0] == 777
    );

    required = 999;

    status = bs_spatial_index_query_candidates(
        index, &query, nullptr, 0, &required
    );

    check(
        "Candidate query reports required capacity",
        status == BS_GEOMETRY_INVALID_ARGUMENT &&
        required >= 2
    );

    std::array<size_t, 3> candidates{999, 999, 999};

    status = bs_spatial_index_query_candidates(
        index,
        &query,
        candidates.data(),
        candidates.size(),
        &required
    );

    check(
        "Returns valid candidate indices",
        status == BS_GEOMETRY_OK &&
        required >= 2 &&
        candidates[0] == 0 &&
        candidates[1] == 1
    );

    check(
        "Rejects null query handle",
        bs_spatial_index_query_candidates(
            nullptr, &query, nullptr, 0, &required
        ) == BS_GEOMETRY_INVALID_ARGUMENT
    );

    check(
        "Rejects null query rectangle",
        bs_spatial_index_query_intersections(
            index, nullptr, nullptr, 0, &required
        ) == BS_GEOMETRY_INVALID_ARGUMENT
    );

    check(
        "Rejects null query count",
        bs_spatial_index_query_intersections(
            index, &query, nullptr, 0, nullptr
        ) == BS_GEOMETRY_INVALID_ARGUMENT
    );

    check(
        "Rejects null buffer with positive capacity",
        bs_spatial_index_query_candidates(
            index, &query, nullptr, 2, &required
        ) == BS_GEOMETRY_INVALID_ARGUMENT
    );

    const BSRectangle2D invalid_query = rectangle(5, 5, 5, 10);

    check(
        "Rejects invalid query rectangle",
        bs_spatial_index_query_intersections(
            index, &invalid_query, nullptr, 0, &required
        ) == BS_GEOMETRY_INVALID_ARGUMENT
    );

    status = bs_spatial_index_clear(index);

    check(
        "Clears spatial index",
        status == BS_GEOMETRY_OK
    );

    status = bs_spatial_index_size(index, &count);

    check(
        "Clear resets rectangle count",
        status == BS_GEOMETRY_OK && count == 0
    );

    status = bs_spatial_index_query_intersections(
        index, &query, nullptr, 0, &required
    );

    check(
        "Cleared index returns empty intersections",
        status == BS_GEOMETRY_OK && required == 0
    );

    check(
        "Rejects null clear handle",
        bs_spatial_index_clear(nullptr) ==
            BS_GEOMETRY_INVALID_ARGUMENT
    );

    bs_spatial_index_destroy(index);
    bs_spatial_index_destroy(nullptr);

    check(
        "Destroy accepts null handle",
        true
    );

    std::cout << "\n============================================\n";
    std::cout << "Passed: " << passed << '\n';
    std::cout << "Failed: " << failed << '\n';
    std::cout << "============================================\n";

    return failed == 0 ? 0 : 1;
}