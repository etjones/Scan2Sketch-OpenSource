"""Convert validated polygon contours into CAD-friendly line/B-spline loops."""

from __future__ import annotations

from copy import deepcopy
import math

from .models import BSplineSegmentMM, LineSegmentMM, PointMM, SegmentLoop
from .models import ArcSegmentMM
from .cad_primitives import deserialize_segment_loop


def _segment_loop_from_hybrid_plan(plan):
    """Preserve reviewed smart-segment boundaries as local CAD edges."""
    selected = []
    for section in plan.get("sections", []):
        candidate = next(
            item for item in section["candidates"]
            if item["id"] == section["selected_candidate_id"]
        )
        points = [PointMM(float(x), float(y)) for x, y in candidate["points_mm"]]
        if len(points) < 2:
            raise ValueError("Ein Smart-Segment besitzt zu wenige Punkte.")
        selected.append((points, candidate))
    if not selected:
        raise ValueError("Der Smart-Segment-Plan ist leer.")
    junctions = []
    for index, (points, candidate) in enumerate(selected):
        following, following_candidate = selected[(index + 1) % len(selected)]
        if candidate.get("locks_endpoints"):
            junctions.append(points[-1])
        elif following_candidate.get("locks_endpoints"):
            junctions.append(following[0])
        else:
            junctions.append(PointMM(
                (points[-1].x_mm + following[0].x_mm) * 0.5,
                (points[-1].y_mm + following[0].y_mm) * 0.5,
            ))
    segments = []
    for index, (points, candidate) in enumerate(selected):
        adjusted = [junctions[index - 1], *points[1:-1], junctions[index]]
        kind = candidate.get("kind")
        if kind == "line" or len(adjusted) == 2:
            segments.append(LineSegmentMM(adjusted[0], adjusted[-1]))
        elif kind == "arc" and len(adjusted) >= 3:
            segments.append(ArcSegmentMM(
                adjusted[0], adjusted[len(adjusted) // 2], adjusted[-1]
            ))
        else:
            segments.append(BSplineSegmentMM(tuple(adjusted), periodic=False))
    return SegmentLoop(
        segments,
        is_hole=str(plan.get("loop_role", "outer")) == "inner",
        closed=True,
    )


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


def _polyline_length(points):
    return sum(
        math.hypot(
            end.x_mm - start.x_mm,
            end.y_mm - start.y_mm,
        )
        for start, end in zip(points, points[1:])
    )


def _line_support_flags(points, *, window_mm, tolerance_mm):
    """Measure straightness over millimetres instead of adjacent pixels."""
    count = len(points)
    flags = [False] * count
    half_window = window_mm * 0.5
    for index in range(count):
        previous = index
        travelled = 0.0
        while travelled < half_window and previous != (index + 1) % count:
            candidate = (previous - 1) % count
            travelled += math.hypot(
                points[previous].x_mm - points[candidate].x_mm,
                points[previous].y_mm - points[candidate].y_mm,
            )
            previous = candidate
        following = index
        travelled = 0.0
        while travelled < half_window and following != (index - 1) % count:
            candidate = (following + 1) % count
            travelled += math.hypot(
                points[following].x_mm - points[candidate].x_mm,
                points[following].y_mm - points[candidate].y_mm,
            )
            following = candidate
        selected = _cyclic_interval(points, previous, following)
        if (
            _polyline_length(selected) >= window_mm * 0.85
            and _maximum_line_deviation(selected) <= tolerance_mm
        ):
            flags[index] = True
    return flags


def _cyclic_true_runs(flags):
    if not any(flags) or all(flags):
        return []
    count = len(flags)
    starts = [
        index for index, value in enumerate(flags) if value and not flags[index - 1]
    ]
    runs = []
    for start in starts:
        end = start
        while flags[(end + 1) % count]:
            end = (end + 1) % count
        runs.append((start, end))
    return runs


def _vectorize_supported_lines(
    points,
    *,
    line_window_mm=6.0,
    line_tolerance_mm=0.50,
    minimum_line_length_mm=4.0,
):
    """Return long measured lines plus spline gaps, or None if inconclusive."""
    if len(points) < 8:
        return None
    flags = _line_support_flags(
        points, window_mm=line_window_mm, tolerance_mm=line_tolerance_mm
    )
    runs = []
    for start, end in _cyclic_true_runs(flags):
        selected = _cyclic_interval(points, start, end)
        if (
            len(selected) >= 2
            and _polyline_length(selected) >= minimum_line_length_mm
            and _maximum_line_deviation(selected) <= line_tolerance_mm
        ):
            runs.append((start, end))
    if not runs:
        return None

    segments = []
    spline_count = 0
    line_count = 0
    def tangent(first, second):
        dx = second.x_mm - first.x_mm
        dy = second.y_mm - first.y_mm
        length = max((dx * dx + dy * dy) ** 0.5, 1e-12)
        return PointMM(dx / length, dy / length)

    for position, (start, end) in enumerate(runs):
        selected = _cyclic_interval(points, start, end)
        segments.append(LineSegmentMM(selected[0], selected[-1]))
        line_count += 1
        next_start = runs[(position + 1) % len(runs)][0]
        gap = _cyclic_interval(points, end, next_start)
        if len(gap) == 2:
            segments.append(LineSegmentMM(gap[0], gap[-1]))
            line_count += 1
        elif len(gap) >= 3:
            following_run = runs[(position + 1) % len(runs)]
            following_points = _cyclic_interval(
                points, following_run[0], following_run[1]
            )
            segments.append(
                BSplineSegmentMM(
                    _densified_interpolation_points(gap),
                    periodic=False,
                    initial_tangent=tangent(selected[0], selected[-1]),
                    final_tangent=tangent(
                        following_points[0], following_points[-1]
                    ),
                )
            )
            spline_count += 1
    return segments, {
        "line_segments": line_count,
        "bspline_segments": spline_count,
        "result_segments": len(segments),
        "line_support_runs": len(runs),
        "line_window_mm": float(line_window_mm),
        "line_tolerance_mm": float(line_tolerance_mm),
        "smooth_junctions": 2 * spline_count,
        "expected_junction_continuity": "C1",
    }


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
    supported = _vectorize_supported_lines(
        points,
        line_tolerance_mm=max(0.50, line_tolerance_mm),
    )
    if supported is not None:
        segments, details = supported
        return SegmentLoop(segments, is_hole=loop.is_hole, closed=loop.closed), {
            "source_points": len(points),
            "hard_corners": 0,
            "corner_angle_degrees": float(corner_angle_degrees),
            "polygon_like": False,
            "strategy": "millimetre-scale-line-support",
            **details,
        }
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
        "expected_spline_continuity": (
            "C2" if spline_count == 1 and len(segments) == 1 else "C0-at-corners"
        ),
    }


def vectorize_geometry_for_sketch(geometry):
    """Prepare reviewed primitives without changing the confirmed preview.

    Polygon loops are the exact geometry shown in the correction canvas.  They
    must remain polygons unless the user has applied a matching smart-segment
    plan.  Automatically fitting a few large splines here used to produce a
    different (and sometimes badly bowed) pad than the accepted preview.
    """
    result = deepcopy(geometry)
    diagnostics = []
    # Reviewed plans remain as provenance for the UI, but the applied polygon
    # is the canonical result.  Reconstructing primitives from the plan here
    # used to make a second, invisible geometry decision after the user had
    # already accepted the green contour.
    segment_loops = list(result.segment_loops)
    exact_primitive_plans = {
        (str(plan.get("role", "outer")), int(plan.get("index", 0))): plan
        for plan in result.metadata.get("cad_primitive_plans", [])
        if plan.get("previewed_exact_primitives") is True
    }
    preserved = {"outer": [], "inner": []}
    for role, loops in (("outer", result.outer_loops), ("inner", result.inner_loops)):
        for index, loop in enumerate(loops):
            plan = exact_primitive_plans.get((role, index))
            current = [[point.x_mm, point.y_mm] for point in loop.normalized_points()]
            if plan is not None and plan.get("applied_loop_points_mm") == current:
                segment_loops.append(deserialize_segment_loop(plan["segment_loop"]))
                diagnostics.append({
                    "role": role,
                    "index": index,
                    "strategy": "previewed-exact-lines-and-arcs",
                    **plan.get("diagnostics", {}),
                })
                continue
            preserved[role].append(loop)
            diagnostics.append({
                "role": role,
                "index": index,
                "strategy": "confirmed-preview-polygon",
                "source_points": len(loop.normalized_points()),
                "result_segments": len(loop.normalized_points()),
            })
    result.segment_loops = segment_loops
    result.outer_loops = preserved["outer"]
    result.inner_loops = preserved["inner"]
    result.metadata["sketch_vectorization"] = diagnostics
    return result
