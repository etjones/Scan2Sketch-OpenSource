"""Controlled polygon simplification with tolerances in millimetres."""

from __future__ import annotations

import math

from .models import PointMM


def _distance_to_segment(point: PointMM, start: PointMM, end: PointMM) -> float:
    dx = end.x_mm - start.x_mm
    dy = end.y_mm - start.y_mm
    if dx == 0 and dy == 0:
        return math.hypot(point.x_mm - start.x_mm, point.y_mm - start.y_mm)
    t = ((point.x_mm - start.x_mm) * dx + (point.y_mm - start.y_mm) * dy) / (dx * dx + dy * dy)
    t = max(0.0, min(1.0, t))
    x = start.x_mm + t * dx
    y = start.y_mm + t * dy
    return math.hypot(point.x_mm - x, point.y_mm - y)


def rdp_open(points: list[PointMM], tolerance_mm: float) -> list[PointMM]:
    if tolerance_mm < 0:
        raise ValueError("Die Vereinfachungstoleranz darf nicht negativ sein.")
    if len(points) <= 2:
        return points[:]
    distances = [_distance_to_segment(p, points[0], points[-1]) for p in points[1:-1]]
    maximum = max(distances, default=0.0)
    if maximum <= tolerance_mm:
        return [points[0], points[-1]]
    split = distances.index(maximum) + 1
    left = rdp_open(points[: split + 1], tolerance_mm)
    right = rdp_open(points[split:], tolerance_mm)
    return left[:-1] + right


def simplify_closed(points: list[PointMM], tolerance_mm: float) -> list[PointMM]:
    """Simplify a closed polygon while retaining a stable farthest split."""
    if len(points) < 3:
        raise ValueError("Eine geschlossene Kontur braucht mindestens drei Punkte.")
    unique = points[:-1] if points[0] == points[-1] else points[:]
    anchor = unique[0]
    split = max(range(1, len(unique)), key=lambda i: math.dist((anchor.x_mm, anchor.y_mm), (unique[i].x_mm, unique[i].y_mm)))
    first = rdp_open(unique[: split + 1], tolerance_mm)
    second = rdp_open(unique[split:] + [unique[0]], tolerance_mm)
    result = first[:-1] + second[:-1]
    if len(result) < 3:
        raise ValueError("Die Toleranz hat die Kontur degeneriert.")
    return result
