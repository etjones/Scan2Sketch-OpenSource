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


def _signed_area(points: list[PointMM]) -> float:
    return 0.5 * sum(
        start.x_mm * end.y_mm - end.x_mm * start.y_mm
        for start, end in zip(points, points[1:] + points[:1])
    )


def _centroid(points: list[PointMM]) -> PointMM:
    return PointMM(
        sum(point.x_mm for point in points) / len(points),
        sum(point.y_mm for point in points) / len(points),
    )


def _bounded(original: PointMM, candidate: PointMM, maximum: float) -> PointMM:
    displacement = _distance(original, candidate)
    if displacement <= maximum:
        return candidate
    ratio = maximum / displacement
    return PointMM(
        original.x_mm + (candidate.x_mm - original.x_mm) * ratio,
        original.y_mm + (candidate.y_mm - original.y_mm) * ratio,
    )


def _resample_closed(points: list[PointMM]) -> list[PointMM]:
    """Redistribute the same point count uniformly along arc length."""
    lengths = [
        _distance(start, end)
        for start, end in zip(points, points[1:] + points[:1])
    ]
    perimeter = sum(lengths)
    if perimeter <= 1e-12:
        return list(points)
    cumulative = [0.0]
    for length in lengths:
        cumulative.append(cumulative[-1] + length)
    result = []
    segment = 0
    for index in range(len(points)):
        target = perimeter * index / len(points)
        while (
            segment + 1 < len(cumulative)
            and cumulative[segment + 1] < target
        ):
            segment += 1
        start = points[segment % len(points)]
        end = points[(segment + 1) % len(points)]
        length = max(lengths[segment % len(points)], 1e-12)
        fraction = (target - cumulative[segment]) / length
        result.append(PointMM(
            start.x_mm + fraction * (end.x_mm - start.x_mm),
            start.y_mm + fraction * (end.y_mm - start.y_mm),
        ))
    return result


def _roughness(
    points: list[PointMM], excluded: set[int] | None = None
) -> float:
    """High-frequency second-difference energy in millimetres."""
    values = []
    excluded = excluded or set()
    for index, point in enumerate(points):
        if index in excluded:
            continue
        previous = points[index - 1]
        following = points[(index + 1) % len(points)]
        values.append(math.hypot(
            previous.x_mm - 2.0 * point.x_mm + following.x_mm,
            previous.y_mm - 2.0 * point.y_mm + following.y_mm,
        ))
    return (
        math.sqrt(sum(value * value for value in values) / len(values))
        if values else 0.0
    )


def smooth_closed_contour(
    points: list[PointMM],
    strength: float = 0.35,
    iterations: int = 2,
    maximum_displacement_mm: float = 0.25,
    protected_corner_angle_deg: float = 125.0,
    preserve_area: bool = True,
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

    source = list(points)
    original = _resample_closed(source)
    source_corners = [
        point
        for index, point in enumerate(source)
        if _corner_angle_degrees(
            source[index - 1],
            point,
            source[(index + 1) % len(source)],
        ) < protected_corner_angle_deg
    ]
    snapped_corner_indices = set()
    for corner in source_corners:
        nearest = min(
            range(len(original)),
            key=lambda index: _distance(original[index], corner),
        )
        original[nearest] = corner
        snapped_corner_indices.add(nearest)
    perimeter = sum(
        _distance(start, end)
        for start, end in zip(original, original[1:] + original[:1])
    )
    spacing = perimeter / len(original)
    corner_span = max(1, int(round(0.8 / max(spacing, 1e-9))))
    protected = {
        index
        for index, point in enumerate(original)
        if _corner_angle_degrees(
            original[(index - corner_span) % len(original)],
            point,
            original[(index + corner_span) % len(original)],
        )
        < protected_corner_angle_deg
    }
    protected.update(snapped_corner_indices)
    protected = {
        (index + offset) % len(original)
        for index in protected
        for offset in (-1, 0, 1)
    }
    original_area = abs(_signed_area(original))
    roughness_exclusions = {
        (index + offset) % len(original)
        for index in protected
        for offset in range(-4, 5)
    }
    roughness_before = _roughness(original, roughness_exclusions)
    current = list(original)
    for _iteration in range(iterations):
        filtered: list[PointMM] = []
        for index, point in enumerate(current):
            if index in protected:
                filtered.append(original[index])
                continue
            neighbours = [
                current[(index + offset) % len(current)]
                for offset in range(-4, 5)
            ]
            weights = (
                1.0, 8.0, 28.0, 56.0, 70.0,
                56.0, 28.0, 8.0, 1.0,
            )
            target_x = sum(
                weight * value.x_mm
                for weight, value in zip(weights, neighbours)
            ) / 256.0
            target_y = sum(
                weight * value.y_mm
                for weight, value in zip(weights, neighbours)
            ) / 256.0
            candidate = PointMM(
                point.x_mm + strength * (target_x - point.x_mm),
                point.y_mm + strength * (target_y - point.y_mm),
            )
            filtered.append(
                _bounded(
                    original[index],
                    candidate,
                    maximum_displacement_mm,
                )
            )
        current = filtered

    if preserve_area and original_area > 1e-12:
        for _area_pass in range(3):
            current_area = abs(_signed_area(current))
            if current_area <= 1e-12:
                break
            scale = math.sqrt(original_area / current_area)
            center = _centroid(current)
            corrected = []
            for index, point in enumerate(current):
                if index in protected:
                    corrected.append(original[index])
                    continue
                candidate = PointMM(
                    center.x_mm + (point.x_mm - center.x_mm) * scale,
                    center.y_mm + (point.y_mm - center.y_mm) * scale,
                )
                corrected.append(
                    _bounded(
                        original[index],
                        candidate,
                        maximum_displacement_mm,
                    )
                )
            current = corrected

    displacements = [_distance(before, after) for before, after in zip(original, current)]
    rms = math.sqrt(sum(value * value for value in displacements) / len(displacements))
    final_area = abs(_signed_area(current))
    roughness_after = _roughness(current, roughness_exclusions)
    return current, {
        "point_count": len(current),
        "protected_corner_count": len(protected),
        "iterations": iterations,
        "strength": strength,
        "maximum_displacement_mm": max(displacements),
        "rms_displacement_mm": rms,
        "preserve_area": preserve_area,
        "area_change_fraction": (
            abs(final_area - original_area) / original_area if original_area > 1e-12 else 0.0
        ),
        "roughness_before_mm": roughness_before,
        "roughness_after_mm": roughness_after,
        "roughness_reduction_fraction": (
            max(0.0, 1.0 - roughness_after / roughness_before)
            if roughness_before > 1e-12 else 0.0
        ),
        "uniform_resampling": True,
    }
