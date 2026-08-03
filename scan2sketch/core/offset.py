"""FreeCAD-independent, millimetre-explicit polygon and circle offsets."""

from __future__ import annotations

from copy import deepcopy
import math

from .models import CircleMM, ContourLoop, PointMM, ScanGeometry
from .validation import signed_area, validate_scan_geometry


def _cross(ax, ay, bx, by):
    return ax * by - ay * bx


def _offset_loop(points, distance_mm: float, miter_limit: float = 6.0):
    count = len(points)
    if count < 3:
        raise ValueError("Eine Offset-Kontur benötigt mindestens drei Punkte.")
    orientation = 1.0 if signed_area(points) > 0 else -1.0
    edges = []
    for start, end in zip(points, points[1:] + points[:1]):
        dx = end.x_mm - start.x_mm
        dy = end.y_mm - start.y_mm
        length = math.hypot(dx, dy)
        if length <= 1e-12:
            raise ValueError("Eine Nullkante kann nicht versetzt werden.")
        ux, uy = dx / length, dy / length
        nx, ny = orientation * uy, orientation * -ux
        edges.append((ux, uy, nx, ny))

    result = []
    for index, vertex in enumerate(points):
        previous = edges[index - 1]
        current = edges[index]
        p = PointMM(
            vertex.x_mm + previous[2] * distance_mm,
            vertex.y_mm + previous[3] * distance_mm,
        )
        q = PointMM(
            vertex.x_mm + current[2] * distance_mm,
            vertex.y_mm + current[3] * distance_mm,
        )
        denominator = _cross(previous[0], previous[1], current[0], current[1])
        if abs(denominator) <= 1e-10:
            candidate = PointMM((p.x_mm + q.x_mm) / 2, (p.y_mm + q.y_mm) / 2)
        else:
            t = _cross(
                q.x_mm - p.x_mm,
                q.y_mm - p.y_mm,
                current[0],
                current[1],
            ) / denominator
            candidate = PointMM(
                p.x_mm + t * previous[0], p.y_mm + t * previous[1]
            )
        miter = math.hypot(
            candidate.x_mm - vertex.x_mm, candidate.y_mm - vertex.y_mm
        )
        if abs(distance_mm) > 1e-12 and miter > abs(distance_mm) * miter_limit:
            result.extend((p, q))
        else:
            result.append(candidate)
    return result


def _robust_offset_loop(points, distance_mm: float, miter_limit: float = 6.0):
    """Offset a concave loop while resolving joins and self-intersections.

    The lightweight line-intersection implementation above is exact and fast
    for ordinary CAD polygons. Very dense concave scan contours can, however,
    produce crossing miters. FreeCAD 1.1 ships Shapely, whose GEOS buffer
    operation resolves those joins as a proper polygonal set.
    """
    try:
        from shapely.geometry import Polygon
    except ImportError as exc:
        raise ValueError(
            "Der robuste XY-Offset für stark konkave Konturen ist nicht verfügbar."
        ) from exc

    source = Polygon([(point.x_mm, point.y_mm) for point in points])
    if not source.is_valid:
        source = source.buffer(0)
    if source.is_empty or source.geom_type not in {"Polygon", "MultiPolygon"}:
        raise ValueError("Die Ausgangskontur kann nicht robust versetzt werden.")
    buffered = source.buffer(
        float(distance_mm),
        quad_segs=8,
        join_style=2,
        mitre_limit=float(miter_limit),
    )
    if buffered.is_empty:
        raise ValueError("Der robuste XY-Offset hat keine Kontur erzeugt.")
    if buffered.geom_type == "MultiPolygon":
        buffered = max(buffered.geoms, key=lambda polygon: polygon.area)
    if buffered.geom_type != "Polygon" or not buffered.is_valid:
        raise ValueError("Der robuste XY-Offset ist topologisch ungültig.")
    coordinates = list(buffered.exterior.coords)
    if len(coordinates) > 1 and coordinates[0] == coordinates[-1]:
        coordinates.pop()
    return [PointMM(float(x), float(y)) for x, y in coordinates]


def offset_scan_geometry(geometry: ScanGeometry, distance_mm: float) -> ScanGeometry:
    """Offset every outer profile; holes remain unchanged by product policy."""
    if distance_mm < 0:
        raise ValueError("Das XY-Spiel darf nicht negativ sein.")
    result = deepcopy(geometry)
    if distance_mm == 0:
        return result
    # An offset creates a new contour; reviewed edge boundaries no longer map
    # exactly to it and must be vectorized from the offset result instead.
    result.metadata.pop("cad_segment_plans", None)
    if result.segment_loops:
        raise ValueError("Segment-Loops werden vom XY-Offset noch nicht unterstützt.")

    result.metadata["source_outer_loops_mm"] = [
        [[point.x_mm, point.y_mm] for point in loop.normalized_points()]
        for loop in geometry.outer_loops
    ]
    result.metadata["source_outer_circles"] = [
        {
            "center": [circle.center.x_mm, circle.center.y_mm],
            "radius_mm": circle.radius_mm,
        }
        for circle in geometry.circles
        if not circle.is_hole
    ]
    result.outer_loops = [
        ContourLoop(
            _offset_loop(loop.normalized_points(), distance_mm),
            is_hole=False,
            closed=True,
        )
        for loop in geometry.outer_loops
    ]
    result.circles = [
        CircleMM(
            circle.center,
            circle.radius_mm + (0.0 if circle.is_hole else distance_mm),
            circle.is_hole,
            circle.rms_residual_mm,
            circle.max_residual_mm,
        )
        for circle in geometry.circles
    ]
    result.metadata["xy_offset_mm"] = float(distance_mm)
    report = validate_scan_geometry(result)
    if not report.valid and result.outer_loops:
        # Retry the complete set so the output does not mix offset semantics.
        result.outer_loops = [
            ContourLoop(
                _robust_offset_loop(loop.normalized_points(), distance_mm),
                is_hole=False,
                closed=True,
            )
            for loop in geometry.outer_loops
        ]
        result.metadata["xy_offset_backend"] = "geos-buffer"
        report = validate_scan_geometry(result)
    else:
        result.metadata["xy_offset_backend"] = "analytic-miter"
    if not report.valid:
        first = next(issue for issue in report.issues if issue.severity == "error")
        raise ValueError(f"XY-Offset erzeugt ungültige Geometrie: {first.message}")
    return result
