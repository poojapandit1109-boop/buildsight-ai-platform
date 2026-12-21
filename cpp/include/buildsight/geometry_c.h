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
#ifdef __cplusplus
}
#endif
