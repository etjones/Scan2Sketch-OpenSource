"""Conservative line/arc decomposition for CAD-ready technical contours."""

from __future__ import annotations

import math

from .models import ArcSegmentMM, ContourLoop, LineSegmentMM, PointMM, SegmentLoop
from .primitive_fitting import fit_arc_segment


def _distance(a, b):
    return math.hypot(a.x_mm - b.x_mm, a.y_mm - b.y_mm)


def _circle_through(a, b, c):
    determinant = 2.0 * (
        a.x_mm * (b.y_mm - c.y_mm)
        + b.x_mm * (c.y_mm - a.y_mm)
        + c.x_mm * (a.y_mm - b.y_mm)
    )
    if abs(determinant) < 1e-12:
        raise ValueError("Arc points are collinear.")
    aa = a.x_mm * a.x_mm + a.y_mm * a.y_mm
    bb = b.x_mm * b.x_mm + b.y_mm * b.y_mm
    cc = c.x_mm * c.x_mm + c.y_mm * c.y_mm
    center = PointMM(
        (aa * (b.y_mm - c.y_mm) + bb * (c.y_mm - a.y_mm) + cc * (a.y_mm - b.y_mm)) / determinant,
        (aa * (c.x_mm - b.x_mm) + bb * (a.x_mm - c.x_mm) + cc * (b.x_mm - a.x_mm)) / determinant,
    )
    return center, _distance(center, a)


def sample_arc(segment: ArcSegmentMM, maximum_sagitta_mm=0.005):
    center, radius = _circle_through(segment.start, segment.midpoint, segment.end)
    angles = [
        math.atan2(point.y_mm - center.y_mm, point.x_mm - center.x_mm)
        for point in (segment.start, segment.midpoint, segment.end)
    ]
    def positive(value):
        return value % (2.0 * math.pi)
    ccw_total = positive(angles[2] - angles[0])
    ccw_middle = positive(angles[1] - angles[0])
    delta = ccw_total if ccw_middle <= ccw_total else ccw_total - 2.0 * math.pi
    maximum_angle = 2.0 * math.acos(max(-1.0, min(1.0, 1.0 - maximum_sagitta_mm / max(radius, maximum_sagitta_mm))))
    steps = max(2, int(math.ceil(abs(delta) / max(maximum_angle, math.radians(2.0)))))
    return [
        PointMM(
            center.x_mm + radius * math.cos(angles[0] + delta * step / steps),
            center.y_mm + radius * math.sin(angles[0] + delta * step / steps),
        )
        for step in range(steps + 1)
    ]


def decompose_loop_to_lines_and_arcs(
    loop: ContourLoop,
    *,
    maximum_arc_error_mm=0.08,
    maximum_arc_coverage_deg=220.0,
):
    """Replace only strongly supported circular runs; retain all other edges."""
    points = list(loop.normalized_points())
    if len(points) < 8:
        return None
    # Put the cyclic storage break on the longest already-straight edge so a
    # rounded recess cannot be split merely because it crosses index zero.
    longest = max(
        range(len(points)),
        key=lambda index: _distance(points[index], points[(index + 1) % len(points)]),
    )
    points = points[longest + 1:] + points[:longest + 1]
    count = len(points)
    candidates = {}
    for start in range(count - 5):
        for end in range(start + 5, min(count, start + 26)):
            source = points[start:end + 1]
            try:
                fit = fit_arc_segment(source)
            except (ValueError, RuntimeError):
                continue
            if (
                fit.angular_coverage_deg <= maximum_arc_coverage_deg
                and fit.rms_residual_mm <= maximum_arc_error_mm * 0.45
                and fit.max_residual_mm <= maximum_arc_error_mm
                and fit.radius_mm >= 0.20
            ):
                # Saving several polygon edges is required; tiny three-point
                # substitutions make editing worse rather than better.
                saving = (end - start) - 1
                candidates[(start, end)] = (saving, fit)
    best = [None] * count
    best[count - 1] = (0, [])
    for index in range(count - 2, -1, -1):
        score, choices = best[index + 1]
        winner = (score, [("line", index, index + 1, None), *choices])
        for (start, end), (saving, fit) in candidates.items():
            if start != index or best[end] is None:
                continue
            following_score, following = best[end]
            proposal = (following_score + saving, [("arc", start, end, fit), *following])
            if proposal[0] > winner[0]:
                winner = proposal
        best[index] = winner
    choices = best[0][1]
    segments = []
    arc_count = 0
    for kind, start, end, fit in choices:
        if kind == "arc":
            segments.append(ArcSegmentMM(fit.start, fit.midpoint, fit.end))
            arc_count += 1
        else:
            segments.append(LineSegmentMM(points[start], points[end]))
    # Closing edge deliberately remains an exact line.
    segments.append(LineSegmentMM(points[-1], points[0]))
    if not arc_count:
        return None
    # Snap line endpoints to neighbouring arc endpoints. This preserves one
    # topological vertex instead of creating near-coincident duplicates.
    junctions = []
    for index, segment in enumerate(segments):
        following = segments[(index + 1) % len(segments)]
        end = segment.end
        start = following.start
        if isinstance(segment, ArcSegmentMM):
            junction = end
        elif isinstance(following, ArcSegmentMM):
            junction = start
        else:
            junction = PointMM((end.x_mm + start.x_mm) * 0.5, (end.y_mm + start.y_mm) * 0.5)
        junctions.append(junction)
    adjusted = []
    for index, segment in enumerate(segments):
        start, end = junctions[index - 1], junctions[index]
        if isinstance(segment, ArcSegmentMM):
            adjusted.append(ArcSegmentMM(start, segment.midpoint, end))
        else:
            adjusted.append(LineSegmentMM(start, end))
    preview = []
    for segment in adjusted:
        sampled = sample_arc(segment) if isinstance(segment, ArcSegmentMM) else [segment.start, segment.end]
        if preview and _distance(preview[-1], sampled[0]) <= 1e-9:
            sampled = sampled[1:]
        preview.extend(sampled)
    if len(preview) > 1 and _distance(preview[0], preview[-1]) <= 1e-9:
        preview.pop()
    return SegmentLoop(adjusted, is_hole=loop.is_hole, closed=True), ContourLoop(
        preview, is_hole=loop.is_hole, closed=True
    ), {
        "arc_count": arc_count,
        "line_count": sum(isinstance(item, LineSegmentMM) for item in adjusted),
        "source_points": len(loop.normalized_points()),
        "preview_points": len(preview),
        "maximum_arc_error_mm": float(maximum_arc_error_mm),
    }


def serialize_segment_loop(loop: SegmentLoop):
    values = []
    for segment in loop.segments:
        if isinstance(segment, ArcSegmentMM):
            values.append({"kind": "arc", "points": [[p.x_mm, p.y_mm] for p in (segment.start, segment.midpoint, segment.end)]})
        else:
            values.append({"kind": "line", "points": [[segment.start.x_mm, segment.start.y_mm], [segment.end.x_mm, segment.end.y_mm]]})
    return {"is_hole": loop.is_hole, "closed": loop.closed, "segments": values}


def deserialize_segment_loop(value):
    segments = []
    for item in value["segments"]:
        points = [PointMM(float(x), float(y)) for x, y in item["points"]]
        segments.append(ArcSegmentMM(*points) if item["kind"] == "arc" else LineSegmentMM(*points))
    return SegmentLoop(segments, bool(value.get("is_hole")), bool(value.get("closed", True)))
