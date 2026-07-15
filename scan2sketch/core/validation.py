"""FreeCAD-independent topology validation with actionable millimetre locations."""

from __future__ import annotations

from dataclasses import dataclass, field
import math
from collections.abc import Sequence

from .models import CircleMM, ContourLoop, PointMM, ScanGeometry


@dataclass(frozen=True)
class ValidationIssue:
    severity: str
    code: str
    message: str
    location: PointMM | None = None
    loop_index: int | None = None
    segment_index: int | None = None


@dataclass
class ValidationReport:
    issues: list[ValidationIssue] = field(default_factory=list)
    outer_loop_count: int = 0
    inner_loop_count: int = 0

    @property
    def valid(self) -> bool:
        return not any(issue.severity == "error" for issue in self.issues)


def signed_area(points: Sequence[PointMM]) -> float:
    return 0.5 * sum(
        first.x_mm * second.y_mm - second.x_mm * first.y_mm
        for first, second in zip(points, points[1:] + points[:1])
    )


def _distance(first: PointMM, second: PointMM) -> float:
    return math.hypot(first.x_mm - second.x_mm, first.y_mm - second.y_mm)


def _cross(a: PointMM, b: PointMM, c: PointMM) -> float:
    return (b.x_mm - a.x_mm) * (c.y_mm - a.y_mm) - (
        b.y_mm - a.y_mm
    ) * (c.x_mm - a.x_mm)


def _point_on_segment(point: PointMM, start: PointMM, end: PointMM, tolerance: float) -> bool:
    if abs(_cross(start, end, point)) > tolerance:
        return False
    return (
        min(start.x_mm, end.x_mm) - tolerance <= point.x_mm <= max(start.x_mm, end.x_mm) + tolerance
        and min(start.y_mm, end.y_mm) - tolerance <= point.y_mm <= max(start.y_mm, end.y_mm) + tolerance
    )


def segment_intersection(
    a: PointMM,
    b: PointMM,
    c: PointMM,
    d: PointMM,
    tolerance: float = 1e-9,
) -> PointMM | None:
    """Return a representative intersection point, including collinear overlap."""
    denominator = (a.x_mm - b.x_mm) * (c.y_mm - d.y_mm) - (
        a.y_mm - b.y_mm
    ) * (c.x_mm - d.x_mm)
    if abs(denominator) <= tolerance:
        for point in (a, b, c, d):
            if _point_on_segment(point, a, b, tolerance) and _point_on_segment(
                point, c, d, tolerance
            ):
                return point
        return None
    first_det = a.x_mm * b.y_mm - a.y_mm * b.x_mm
    second_det = c.x_mm * d.y_mm - c.y_mm * d.x_mm
    x = (first_det * (c.x_mm - d.x_mm) - (a.x_mm - b.x_mm) * second_det) / denominator
    y = (first_det * (c.y_mm - d.y_mm) - (a.y_mm - b.y_mm) * second_det) / denominator
    point = PointMM(x, y)
    if _point_on_segment(point, a, b, tolerance) and _point_on_segment(
        point, c, d, tolerance
    ):
        return point
    return None


def point_in_polygon(point: PointMM, polygon: Sequence[PointMM]) -> bool:
    inside = False
    previous = polygon[-1]
    for current in polygon:
        if _point_on_segment(point, previous, current, 1e-9):
            return True
        if (current.y_mm > point.y_mm) != (previous.y_mm > point.y_mm):
            crossing_x = (
                (previous.x_mm - current.x_mm)
                * (point.y_mm - current.y_mm)
                / (previous.y_mm - current.y_mm)
                + current.x_mm
            )
            if point.x_mm < crossing_x:
                inside = not inside
        previous = current
    return inside


def _point_segment_distance(point: PointMM, start: PointMM, end: PointMM) -> float:
    dx = end.x_mm - start.x_mm
    dy = end.y_mm - start.y_mm
    denominator = dx * dx + dy * dy
    if denominator == 0:
        return _distance(point, start)
    fraction = max(
        0.0,
        min(
            1.0,
            ((point.x_mm - start.x_mm) * dx + (point.y_mm - start.y_mm) * dy)
            / denominator,
        ),
    )
    projection = PointMM(start.x_mm + fraction * dx, start.y_mm + fraction * dy)
    return _distance(point, projection)


def _loop_segments(points: Sequence[PointMM]):
    return list(zip(points, points[1:] + points[:1]))


def _quantized(point: PointMM, tolerance: float) -> tuple[int, int]:
    return (round(point.x_mm / tolerance), round(point.y_mm / tolerance))


def _validate_loop(
    loop: ContourLoop,
    loop_index: int,
    minimum_segment_mm: float,
    tolerance_mm: float,
) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []
    points = loop.normalized_points()
    if not loop.closed:
        issues.append(
            ValidationIssue("error", "open_loop", "Kontur ist nicht geschlossen.", points[-1] if points else None, loop_index)
        )
    if len(points) < 3:
        issues.append(
            ValidationIssue("error", "too_few_points", "Kontur benötigt mindestens drei verschiedene Punkte.", points[0] if points else None, loop_index)
        )
        return issues
    segments = _loop_segments(points)
    seen_edges: dict[tuple[tuple[int, int], tuple[int, int]], int] = {}
    degrees: dict[tuple[int, int], int] = {}
    for index, (start, end) in enumerate(segments):
        length = _distance(start, end)
        if length <= tolerance_mm:
            issues.append(
                ValidationIssue("error", "zero_edge", "Nullkante beziehungsweise doppelte Folgepunkte.", start, loop_index, index)
            )
        elif length < minimum_segment_mm:
            issues.append(
                ValidationIssue("warning", "short_edge", f"Sehr kurze Kante: {length:.3f} mm.", start, loop_index, index)
            )
        start_key = _quantized(start, tolerance_mm)
        end_key = _quantized(end, tolerance_mm)
        edge_key = tuple(sorted((start_key, end_key)))
        if edge_key in seen_edges:
            issues.append(
                ValidationIssue("error", "duplicate_edge", "Doppelte Kante erkannt.", start, loop_index, index)
            )
        else:
            seen_edges[edge_key] = index
        degrees[start_key] = degrees.get(start_key, 0) + 1
        degrees[end_key] = degrees.get(end_key, 0) + 1
    for key, degree in degrees.items():
        if degree > 2:
            location = PointMM(key[0] * tolerance_mm, key[1] * tolerance_mm)
            issues.append(
                ValidationIssue("error", "branch_vertex", f"Verzweigung mit {degree} ankommenden Segmenten.", location, loop_index)
            )
    count = len(segments)
    for first_index, (a, b) in enumerate(segments):
        for second_index in range(first_index + 1, count):
            if second_index in {first_index, (first_index + 1) % count}:
                continue
            if first_index == 0 and second_index == count - 1:
                continue
            c, d = segments[second_index]
            intersection = segment_intersection(a, b, c, d, tolerance_mm)
            if intersection is not None:
                issues.append(
                    ValidationIssue("error", "self_intersection", "Kontur überschneidet sich selbst.", intersection, loop_index, first_index)
                )
    if abs(signed_area(points)) <= tolerance_mm * tolerance_mm:
        issues.append(
            ValidationIssue("error", "zero_area", "Kontur schließt keine messbare Fläche ein.", points[0], loop_index)
        )
    return issues


def validate_scan_geometry(
    geometry: ScanGeometry,
    minimum_segment_mm: float = 0.05,
    tolerance_mm: float = 1e-5,
) -> ValidationReport:
    outer_circles = [circle for circle in geometry.circles if not circle.is_hole]
    report = ValidationReport(
        outer_loop_count=len(geometry.outer_loops) + len(outer_circles),
        inner_loop_count=len(geometry.inner_loops) + sum(circle.is_hole for circle in geometry.circles),
    )
    if not geometry.outer_loops and not geometry.segment_loops and not outer_circles:
        report.issues.append(
            ValidationIssue("error", "missing_outer_loop", "Keine Außenkontur vorhanden.")
        )
        return report
    all_loops = geometry.outer_loops + geometry.inner_loops
    for index, loop in enumerate(all_loops):
        report.issues.extend(
            _validate_loop(loop, index, minimum_segment_mm, tolerance_mm)
        )
    for outer_index, outer in enumerate(geometry.outer_loops):
        if signed_area(outer.normalized_points()) < 0:
            report.issues.append(
                ValidationIssue("warning", "outer_orientation", "Außenkontur ist im Uhrzeigersinn orientiert.", outer.normalized_points()[0], outer_index)
            )
    for hole_offset, hole in enumerate(geometry.inner_loops):
        hole_index = len(geometry.outer_loops) + hole_offset
        points = hole.normalized_points()
        containing_loops = [
            outer
            for outer in geometry.outer_loops
            if all(point_in_polygon(point, outer.normalized_points()) for point in points)
        ]
        containing_circles = [
            outer
            for outer in outer_circles
            if all(_distance(point, outer.center) < outer.radius_mm - tolerance_mm for point in points)
        ]
        if len(containing_loops) + len(containing_circles) != 1:
            report.issues.append(
                ValidationIssue("error", "hole_not_in_one_outer", "Innenkontur liegt nicht eindeutig in genau einer Außenkontur.", points[0] if points else None, hole_index)
            )
        if signed_area(points) > 0:
            report.issues.append(
                ValidationIssue("warning", "hole_orientation", "Innenkontur hat dieselbe Orientierung wie eine Außenkontur.", points[0] if points else None, hole_index)
            )
    holes = geometry.inner_loops
    for first_index, first in enumerate(holes):
        first_segments = _loop_segments(first.normalized_points())
        for second_index in range(first_index + 1, len(holes)):
            second = holes[second_index]
            hit = None
            for a, b in first_segments:
                for c, d in _loop_segments(second.normalized_points()):
                    hit = segment_intersection(a, b, c, d, tolerance_mm)
                    if hit:
                        break
                if hit:
                    break
            if hit:
                report.issues.append(
                    ValidationIssue("error", "intersecting_holes", "Zwei Innenkonturen schneiden sich.", hit, len(geometry.outer_loops) + first_index)
                )
    for circle_index, circle in enumerate(geometry.circles):
        if circle.radius_mm <= tolerance_mm:
            report.issues.append(
                ValidationIssue("error", "invalid_circle", "Kreisradius ist null oder negativ.", circle.center)
            )
            continue
        if circle.is_hole:
            containing = []
            for outer in geometry.outer_loops:
                polygon = outer.normalized_points()
                if point_in_polygon(circle.center, polygon):
                    clearance = min(
                        _point_segment_distance(circle.center, start, end)
                        for start, end in _loop_segments(polygon)
                    )
                    if clearance > circle.radius_mm + tolerance_mm:
                        containing.append(outer)
            for outer in outer_circles:
                if (
                    _distance(circle.center, outer.center) + circle.radius_mm
                    < outer.radius_mm - tolerance_mm
                ):
                    containing.append(outer)
            if len(containing) != 1:
                report.issues.append(
                    ValidationIssue("error", "circle_hole_not_in_one_outer", "Kreisloch liegt nicht vollständig in genau einer Außenkontur.", circle.center, circle_index)
                )
    hole_circles = [circle for circle in geometry.circles if circle.is_hole]
    for first_index, first in enumerate(hole_circles):
        for second in hole_circles[first_index + 1 :]:
            if _distance(first.center, second.center) <= first.radius_mm + second.radius_mm + tolerance_mm:
                midpoint = PointMM(
                    (first.center.x_mm + second.center.x_mm) / 2,
                    (first.center.y_mm + second.center.y_mm) / 2,
                )
                report.issues.append(
                    ValidationIssue("error", "intersecting_circle_holes", "Zwei Kreisöffnungen überlappen oder berühren sich.", midpoint)
                )
    return report
