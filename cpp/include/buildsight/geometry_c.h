#pragma once

#include <stddef.h>

#ifdef _WIN32
    #ifdef BUILDSIGHT_GEOMETRY_EXPORTS
        #define BS_GEOMETRY_API __declspec(dllexport)
    #else
        #define BS_GEOMETRY_API
    #endif
#else
    #define BS_GEOMETRY_API
#endif

#ifdef __cplusplus
extern "C" {
#endif

typedef enum BSGeometryStatus {
    BS_GEOMETRY_OK = 0,
    BS_GEOMETRY_INVALID_ARGUMENT = 1,
    BS_GEOMETRY_INTERNAL_ERROR = 2
} BSGeometryStatus;

typedef struct BSPoint2D {
    double x;
    double y;
} BSPoint2D;

typedef struct BSLineSegment2D {
    BSPoint2D start;
    BSPoint2D end;
} BSLineSegment2D;

typedef struct BSRectangle2D {
    BSPoint2D minimum;
    BSPoint2D maximum;
} BSRectangle2D;

/* Opaque uniform-grid spatial index handle. */
typedef struct BSSpatialIndex BSSpatialIndex;

BS_GEOMETRY_API BSGeometryStatus bs_geometry_distance(
    const BSPoint2D* first,
    const BSPoint2D* second,
    double* result
);

BS_GEOMETRY_API BSGeometryStatus bs_line_segment_length(
    const BSLineSegment2D* segment,
    double* result
);

BS_GEOMETRY_API BSGeometryStatus bs_rectangle_area(
    const BSRectangle2D* rectangle,
    double* result
);

BS_GEOMETRY_API BSGeometryStatus bs_rectangle_perimeter(
    const BSRectangle2D* rectangle,
    double* result
);

BS_GEOMETRY_API BSGeometryStatus bs_geometry_distance_batch(
    const BSPoint2D* first,
    const BSPoint2D* second,
    double* results,
    size_t count
);

BS_GEOMETRY_API BSGeometryStatus bs_line_segment_length_batch(
    const BSLineSegment2D* segments,
    double* results,
    size_t count
);

BS_GEOMETRY_API BSGeometryStatus bs_rectangle_area_batch(
    const BSRectangle2D* rectangles,
    double* results,
    size_t count
);

BS_GEOMETRY_API BSGeometryStatus bs_rectangle_perimeter_batch(
    const BSRectangle2D* rectangles,
    double* results,
    size_t count
);

/* Spatial queries. Boolean outputs are 0 or 1. */

BS_GEOMETRY_API BSGeometryStatus bs_collection_bounds(
    const BSRectangle2D* rectangles,
    size_t count,
    BSRectangle2D* result
);

BS_GEOMETRY_API BSGeometryStatus bs_point_in_rectangle(
    const BSPoint2D* point,
    const BSRectangle2D* rectangle,
    int* result
);

BS_GEOMETRY_API BSGeometryStatus bs_rectangles_intersect(
    const BSRectangle2D* first,
    const BSRectangle2D* second,
    int* result
);

BS_GEOMETRY_API BSGeometryStatus bs_point_in_rectangle_batch(
    const BSPoint2D* points,
    const BSRectangle2D* rectangle,
    int* results,
    size_t count
);

/* Uniform-grid spatial index API. */

BS_GEOMETRY_API BSGeometryStatus bs_spatial_index_create(
    const BSRectangle2D* bounds,
    size_t rows,
    size_t columns,
    BSSpatialIndex** result
);

BS_GEOMETRY_API void bs_spatial_index_destroy(
    BSSpatialIndex* index
);

BS_GEOMETRY_API BSGeometryStatus bs_spatial_index_insert(
    BSSpatialIndex* index,
    const BSRectangle2D* rectangle
);

/*
 * Query functions support a two-call pattern:
 * 1. Pass indices=NULL and capacity=0 to obtain required_count.
 * 2. Allocate that many indices and call again.
 *
 * If capacity is insufficient, INVALID_ARGUMENT is returned,
 * required_count is updated, and the output buffer is unchanged.
 */

BS_GEOMETRY_API BSGeometryStatus bs_spatial_index_query_candidates(
    const BSSpatialIndex* index,
    const BSRectangle2D* rectangle,
    size_t* indices,
    size_t capacity,
    size_t* required_count
);

BS_GEOMETRY_API BSGeometryStatus bs_spatial_index_query_intersections(
    const BSSpatialIndex* index,
    const BSRectangle2D* rectangle,
    size_t* indices,
    size_t capacity,
    size_t* required_count
);

BS_GEOMETRY_API BSGeometryStatus bs_spatial_index_clear(
    BSSpatialIndex* index
);

BS_GEOMETRY_API BSGeometryStatus bs_spatial_index_size(
    const BSSpatialIndex* index,
    size_t* result
);
#ifdef __cplusplus
}
#endif
