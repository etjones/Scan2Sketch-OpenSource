"""Corner-preserving smoothing for closed millimetre contour loops."""

from __future__ import annotations

import math

from .models import PointMM


def _distance(a: PointMM, b: PointMM) -> float:
    return math.hypot(a.x_mm - b.x_mm, a.y_mm - b.y_mm)


def _corner_angle_degrees(previous: PointMM, point: PointMM, following: PointMM) -> float:
    ax, ay = previous.x_mm - point.x_mm, previous.y_mm - point.y_mm
    bx, by = following.x_mm - point.x_mm, following.y_mm - point.y_mm
    denominator = math.hypot(ax, ay) * math.hypot(bx, by)
    if denominator <= 1e-12:
        return 0.0
    cosine = max(-1.0, min(1.0, (ax * bx + ay * by) / denominator))
    return math.degrees(math.acos(cosine))


def smooth_closed_contour(
    points: list[PointMM],
    strength: float = 0.35,
    iterations: int = 2,
    maximum_displacement_mm: float = 0.25,
    protected_corner_angle_deg: float = 145.0,
) -> tuple[list[PointMM], dict[str, float | int]]:
    """Smooth scan noise while protecting distinct corners and limiting drift.

    The filter moves a point towards the midpoint of its neighbours.  Every
    result is capped relative to the original scan contour, so repeated filter
    passes cannot silently change a dimension without a known bound.
    """
    if len(points) < 5:
        raise ValueError("Zum Glätten werden mindestens fünf Konturpunkte benötigt.")
    if not 0.0 < strength <= 1.0:
        raise ValueError("Die Glättungsstärke muss zwischen 0 und 1 liegen.")
    if iterations < 1 or iterations > 20:
        raise ValueError("Es sind 1 bis 20 Glättungsdurchläufe erlaubt.")
    if maximum_displacement_mm <= 0:
        raise ValueError("Die maximale Verschiebung muss größer als 0 mm sein.")

    original = list(points)
    protected = {
        index
        for index, point in enumerate(original)
        if _corner_angle_degrees(original[index - 1], point, original[(index + 1) % len(original)])
        < protected_corner_angle_deg
    }
    current = list(original)
    for _iteration in range(iterations):
        updated: list[PointMM] = []
        for index, point in enumerate(current):
            if index in protected:
                updated.append(original[index])
                continue
            previous = current[index - 1]
            following = current[(index + 1) % len(current)]
            target_x = (previous.x_mm + following.x_mm) * 0.5
            target_y = (previous.y_mm + following.y_mm) * 0.5
            candidate = PointMM(
                point.x_mm + strength * (target_x - point.x_mm),
                point.y_mm + strength * (target_y - point.y_mm),
            )
            displacement = _distance(original[index], candidate)
            if displacement > maximum_displacement_mm:
                ratio = maximum_displacement_mm / displacement
                candidate = PointMM(
                    original[index].x_mm + (candidate.x_mm - original[index].x_mm) * ratio,
                    original[index].y_mm + (candidate.y_mm - original[index].y_mm) * ratio,
                )
            updated.append(candidate)
        current = updated

    displacements = [_distance(before, after) for before, after in zip(original, current)]
    rms = math.sqrt(sum(value * value for value in displacements) / len(displacements))
    return current, {
        "point_count": len(current),
        "protected_corner_count": len(protected),
        "iterations": iterations,
        "strength": strength,
        "maximum_displacement_mm": max(displacements),
        "rms_displacement_mm": rms,
    }
