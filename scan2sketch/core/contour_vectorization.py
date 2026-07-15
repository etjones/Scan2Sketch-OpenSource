"""Convert validated polygon contours into CAD-friendly line/B-spline loops."""

from __future__ import annotations

from copy import deepcopy
import math

from .models import BSplineSegmentMM, LineSegmentMM, PointMM, SegmentLoop


def _turn_degrees(previous, current, following):
    first = (current.x_mm - previous.x_mm, current.y_mm - previous.y_mm)
    second = (following.x_mm - current.x_mm, following.y_mm - current.y_mm)
    first_length = math.hypot(*first)
    second_length = math.hypot(*second)
    if first_length <= 1e-12 or second_length <= 1e-12:
        return 180.0
    cosine = (first[0] * second[0] + first[1] * second[1]) / (
        first_length * second_length
    )
    return math.degrees(math.acos(max(-1.0, min(1.0, cosine))))


def _maximum_line_deviation(points):
    start, end = points[0], points[-1]
    dx = end.x_mm - start.x_mm
    dy = end.y_mm - start.y_mm
    length = math.hypot(dx, dy)
    if length <= 1e-12:
        return float("inf")
    return max(
        abs(
            dy * point.x_mm
            - dx * point.y_mm
            + end.x_mm * start.y_mm
            - end.y_mm * start.x_mm
        )
        / length
        for point in points
    )


def _cyclic_interval(points, start, end):
    selected = [points[start]]
    index = start
    while index != end:
        index = (index + 1) % len(points)
        selected.append(points[index])
    return selected


def _densified_interpolation_points(points, periodic=False):
    """Add chord midpoints so cubic interpolation cannot bow far from the mask."""
    result = []
    pair_count = len(points) if periodic else len(points) - 1
    for index in range(pair_count):
        start = points[index]
        end = points[(index + 1) % len(points)]
        result.append(start)
        result.append(
            PointMM(
                (start.x_mm + end.x_mm) / 2.0,
                (start.y_mm + end.y_mm) / 2.0,
            )
        )
    if not periodic:
        result.append(points[-1])
    return tuple(result)


def vectorize_contour_loop(
    loop,
    *,
    corner_angle_degrees=35.0,
    line_tolerance_mm=0.30,
):
    """Preserve corners, collapse straight runs, spline smooth intervals."""
    points = loop.normalized_points()
    if len(points) < 3:
        raise ValueError("Eine Kontur braucht mindestens drei Punkte.")
    hard_corners = [
        index
        for index, point in enumerate(points)
        if _turn_degrees(points[index - 1], point, points[(index + 1) % len(points)])
        >= corner_angle_degrees
    ]
    segments = []
    spline_count = 0
    line_count = 0
    polygon_like = False
    if len(hard_corners) < 2:
        if len(points) >= 5:
            segments.append(
                BSplineSegmentMM(
                    _densified_interpolation_points(points, periodic=True),
                    periodic=True,
                )
            )
            spline_count = 1
        else:
            for index, start in enumerate(points):
                segments.append(LineSegmentMM(start, points[(index + 1) % len(points)]))
                line_count += 1
    else:
        intervals = [
            _cyclic_interval(
                points,
                start_index,
                hard_corners[(position + 1) % len(hard_corners)],
            )
            for position, start_index in enumerate(hard_corners)
        ]
        # A scanned polygon can contain one extra pixel-derived vertex per
        # side.  Relax all sides together only when *every* corner-to-corner
        # interval is line-like.  This avoids flattening isolated organic runs.
        polygon_like = all(
            len(selected) == 2 or _maximum_line_deviation(selected) <= 0.50
            for selected in intervals
        )
        for selected in intervals:
            accepted_line_deviation = 0.50 if polygon_like else line_tolerance_mm
            if (
                len(selected) == 2
                or _maximum_line_deviation(selected) <= accepted_line_deviation
            ):
                segments.append(LineSegmentMM(selected[0], selected[-1]))
                line_count += 1
            elif len(selected) >= 3:
                segments.append(
                    BSplineSegmentMM(
                        _densified_interpolation_points(selected), periodic=False
                    )
                )
                spline_count += 1
    return SegmentLoop(segments, is_hole=loop.is_hole, closed=loop.closed), {
        "source_points": len(points),
        "hard_corners": len(hard_corners),
        "line_segments": line_count,
        "bspline_segments": spline_count,
        "result_segments": len(segments),
        "corner_angle_degrees": float(corner_angle_degrees),
        "line_tolerance_mm": float(line_tolerance_mm),
        "polygon_like": polygon_like,
    }


def vectorize_geometry_for_sketch(geometry):
    """Return a copy whose polygon loops use line/B-spline primitives."""
    result = deepcopy(geometry)
    diagnostics = []
    segment_loops = list(result.segment_loops)
    for role, loops in (("outer", result.outer_loops), ("inner", result.inner_loops)):
        for index, loop in enumerate(loops):
            segment_loop, details = vectorize_contour_loop(loop)
            segment_loops.append(segment_loop)
            diagnostics.append({"role": role, "index": index, **details})
    result.segment_loops = segment_loops
    result.outer_loops = []
    result.inner_loops = []
    result.metadata["sketch_vectorization"] = diagnostics
    return result
