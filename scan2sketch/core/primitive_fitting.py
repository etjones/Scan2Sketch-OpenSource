"""Fit mathematical primitives and report their errors in millimetres."""

from __future__ import annotations

from dataclasses import dataclass
import math
from collections.abc import Sequence

from .models import CircleMM, PointMM


@dataclass(frozen=True)
class RegularPolygonFit:
    vertices: list[PointMM]
    center: PointMM
    circumradius_mm: float
    rotation_rad: float
    rms_residual_mm: float
    max_residual_mm: float
    p95_residual_mm: float
    sample_count: int

    @property
    def across_flats_mm(self) -> float:
        sides = len(self.vertices)
        return 2.0 * self.circumradius_mm * math.cos(math.pi / sides)


@dataclass(frozen=True)
class LineFit:
    start: PointMM
    end: PointMM
    rms_residual_mm: float
    max_residual_mm: float
    sample_count: int


@dataclass(frozen=True)
class ArcFit:
    center: PointMM
    radius_mm: float
    start: PointMM
    midpoint: PointMM
    end: PointMM
    angular_coverage_deg: float
    rms_residual_mm: float
    max_residual_mm: float
    sample_count: int


def _require_numeric_stack():
    try:
        import numpy as np
    except ImportError as exc:
        raise RuntimeError("Primitive Fitting benötigt NumPy und SciPy.") from exc
    try:
        from scipy.optimize import minimize
    except ImportError:
        minimize = None
    return np, minimize


def _nelder_mead(np, objective, initial, maxiter=1200):
    """Small NumPy-only fallback for isolated installable runtimes."""
    initial = np.asarray(initial, dtype=float)
    count = len(initial)
    steps = np.maximum(
        np.abs(initial) * 0.04,
        np.asarray([0.15, 0.15, 0.15, 0.03]),
    )
    simplex = [initial]
    for index in range(count):
        point = initial.copy()
        point[index] += steps[index]
        simplex.append(point)
    simplex = np.asarray(simplex)
    values = np.asarray([objective(point) for point in simplex])
    for _iteration in range(maxiter):
        order = np.argsort(values)
        simplex, values = simplex[order], values[order]
        spread = np.linalg.norm(simplex[1:] - simplex[0], axis=1)
        if float(np.max(spread)) < 1e-7:
            break
        centroid = np.mean(simplex[:-1], axis=0)
        reflected = centroid + (centroid - simplex[-1])
        reflected_value = objective(reflected)
        if values[0] <= reflected_value < values[-2]:
            simplex[-1], values[-1] = reflected, reflected_value
            continue
        if reflected_value < values[0]:
            expanded = centroid + 2.0 * (reflected - centroid)
            expanded_value = objective(expanded)
            if expanded_value < reflected_value:
                simplex[-1], values[-1] = expanded, expanded_value
            else:
                simplex[-1], values[-1] = reflected, reflected_value
            continue
        contracted = centroid + 0.5 * (simplex[-1] - centroid)
        contracted_value = objective(contracted)
        if contracted_value < values[-1]:
            simplex[-1], values[-1] = contracted, contracted_value
            continue
        simplex[1:] = simplex[0] + 0.5 * (
            simplex[1:] - simplex[0]
        )
        values[1:] = [
            objective(point) for point in simplex[1:]
        ]
    best = int(np.argmin(values))
    return simplex[best], float(values[best])


def fit_regular_polygon(
    points: Sequence[PointMM],
    sides: int,
    robust_transition_mm: float = 0.25,
) -> RegularPolygonFit:
    """Fit a regular polygon without silently accepting it as target geometry."""
    if sides < 3:
        raise ValueError("Ein Polygon benötigt mindestens drei Seiten.")
    if len(points) < sides:
        raise ValueError("Für den Polygonfit sind zu wenige Randpunkte vorhanden.")
    np, minimize = _require_numeric_stack()
    samples = np.array([[point.x_mm, point.y_mm] for point in points], dtype=float)
    initial_center = samples.mean(axis=0)
    initial_radius = float(np.mean(np.linalg.norm(samples - initial_center, axis=1)))

    def vertices(parameters):
        center_x, center_y, radius, rotation = parameters
        angles = rotation + np.arange(sides) * (2.0 * np.pi / sides)
        return np.column_stack(
            (center_x + radius * np.cos(angles), center_y + radius * np.sin(angles))
        )

    def distances(parameters):
        polygon = vertices(parameters)
        result = np.full(len(samples), np.inf)
        for index in range(sides):
            start = polygon[index]
            end = polygon[(index + 1) % sides]
            direction = end - start
            fraction = np.clip(
                ((samples - start) @ direction) / (direction @ direction), 0.0, 1.0
            )
            projections = start + fraction[:, None] * direction
            result = np.minimum(result, np.linalg.norm(samples - projections, axis=1))
        return result

    def objective(parameters):
        residuals = distances(parameters)
        transition = robust_transition_mm
        huber = np.where(
            residuals <= transition,
            0.5 * residuals**2,
            transition * (residuals - 0.5 * transition),
        )
        return float(np.mean(huber))

    best = None
    for rotation in np.linspace(0.0, 2.0 * np.pi / sides, 13):
        initial = [
            initial_center[0], initial_center[1],
            initial_radius, rotation,
        ]
        if minimize is not None:
            candidate = minimize(
                objective,
                initial,
                method="Nelder-Mead",
                options={
                    "maxiter": 3000,
                    "xatol": 1e-8,
                    "fatol": 1e-10,
                },
            )
            parameters, value = candidate.x, float(candidate.fun)
        else:
            parameters, value = _nelder_mead(
                np, objective, initial
            )
        if best is None or value < best[0]:
            best = (value, parameters)
    fitted_vertices = vertices(best[1])
    residuals = distances(best[1])
    return RegularPolygonFit(
        vertices=[PointMM(float(x), float(y)) for x, y in fitted_vertices],
        center=PointMM(float(best[1][0]), float(best[1][1])),
        circumradius_mm=float(best[1][2]),
        rotation_rad=float(best[1][3]),
        rms_residual_mm=float(np.sqrt(np.mean(residuals**2))),
        max_residual_mm=float(np.max(residuals)),
        p95_residual_mm=float(np.percentile(residuals, 95)),
        sample_count=len(samples),
    )


def refine_circle(
    points: Sequence[PointMM],
    initial: CircleMM,
) -> CircleMM:
    """Robustly refine a circle from edge samples near an initial candidate."""
    if len(points) < 6:
        raise ValueError("Für einen Kreisfit sind mindestens sechs Randpunkte nötig.")
    try:
        import numpy as np
    except ImportError as exc:
        raise RuntimeError("Kreis-Fitting benötigt NumPy.") from exc
    samples = np.array([[point.x_mm, point.y_mm] for point in points], dtype=float)

    def residuals(parameters):
        center_x, center_y, radius = parameters
        return np.linalg.norm(samples - np.array([center_x, center_y]), axis=1) - radius

    parameters = np.array(
        [initial.center.x_mm, initial.center.y_mm, initial.radius_mm], dtype=float
    )
    # Robust Gauss-Newton refinement. Keeping this NumPy-only avoids forcing the
    # optional segmentation helper to ship SciPy merely to fit one circle.
    for _iteration in range(20):
        offsets = samples - parameters[:2]
        distances = np.linalg.norm(offsets, axis=1)
        distances = np.maximum(distances, 1e-12)
        errors = distances - parameters[2]
        transition = 0.10
        weights = np.ones_like(errors)
        outliers = np.abs(errors) > transition
        weights[outliers] = transition / np.abs(errors[outliers])
        jacobian = np.column_stack(
            (-offsets[:, 0] / distances, -offsets[:, 1] / distances, -np.ones(len(samples)))
        )
        root_weights = np.sqrt(weights)
        delta, _residuals, _rank, _singular = np.linalg.lstsq(
            jacobian * root_weights[:, None], -errors * root_weights, rcond=None
        )
        parameters += delta
        parameters[2] = max(parameters[2], 1e-9)
        if float(np.linalg.norm(delta)) < 1e-10:
            break
    errors = residuals(parameters)
    return CircleMM(
        center=PointMM(float(parameters[0]), float(parameters[1])),
        radius_mm=float(parameters[2]),
        is_hole=initial.is_hole,
        rms_residual_mm=float(np.sqrt(np.mean(errors**2))),
        max_residual_mm=float(np.max(np.abs(errors))),
    )


def fit_circle_candidate(
    points: Sequence[PointMM],
    *,
    is_hole: bool,
) -> CircleMM:
    """Fit a circle without assuming that the sampled contour is circular."""
    if len(points) < 6:
        raise ValueError("Für einen Kreiskandidaten sind mindestens sechs Randpunkte nötig.")
    try:
        import numpy as np
    except ImportError as exc:
        raise RuntimeError("Kreis-Fitting benötigt NumPy.") from exc
    samples = np.array([[point.x_mm, point.y_mm] for point in points], dtype=float)
    center = samples.mean(axis=0)
    radius = float(np.mean(np.linalg.norm(samples - center, axis=1)))
    return refine_circle(
        points,
        CircleMM(PointMM(float(center[0]), float(center[1])), radius, is_hole=is_hole),
    )


def fit_line_segment(points: Sequence[PointMM]) -> LineFit:
    """Orthogonally fit a finite line to a selected contour run."""
    if len(points) < 2:
        raise ValueError("Für eine Gerade sind mindestens zwei Konturpunkte nötig.")
    try:
        import numpy as np
    except ImportError as exc:
        raise RuntimeError("Geraden-Fitting benötigt NumPy.") from exc
    samples = np.array([[point.x_mm, point.y_mm] for point in points], dtype=float)
    center = samples.mean(axis=0)
    _u, _singular, vh = np.linalg.svd(samples - center, full_matrices=False)
    direction = vh[0]
    # Preserve the selected contour's traversal direction.
    if float((samples[-1] - samples[0]) @ direction) < 0:
        direction = -direction
    positions = (samples - center) @ direction
    start = center + float(positions.min()) * direction
    end = center + float(positions.max()) * direction
    projected = center + positions[:, None] * direction
    residuals = np.linalg.norm(samples - projected, axis=1)
    return LineFit(
        PointMM(float(start[0]), float(start[1])),
        PointMM(float(end[0]), float(end[1])),
        float(np.sqrt(np.mean(residuals**2))),
        float(np.max(residuals)),
        len(points),
    )


def fit_arc_segment(points: Sequence[PointMM]) -> ArcFit:
    """Fit an ordered open contour run as a true circular arc."""
    if len(points) < 6:
        raise ValueError("Für einen Kreisbogen sind mindestens sechs Punkte nötig.")
    circle = fit_circle_candidate(points, is_hole=False)
    try:
        import numpy as np
    except ImportError as exc:
        raise RuntimeError("Bogen-Fitting benötigt NumPy.") from exc
    angles = np.unwrap(np.asarray([
        math.atan2(
            point.y_mm - circle.center.y_mm,
            point.x_mm - circle.center.x_mm,
        )
        for point in points
    ]))
    coverage = abs(float(angles[-1] - angles[0]))
    if coverage < math.radians(12) or coverage > math.radians(350):
        raise ValueError("Der Abschnitt besitzt keine plausible Bogenabdeckung.")
    middle_angle = 0.5 * (float(angles[0]) + float(angles[-1]))

    def point_at(angle):
        return PointMM(
            circle.center.x_mm + circle.radius_mm * math.cos(angle),
            circle.center.y_mm + circle.radius_mm * math.sin(angle),
        )

    return ArcFit(
        circle.center,
        circle.radius_mm,
        point_at(float(angles[0])),
        point_at(middle_angle),
        point_at(float(angles[-1])),
        math.degrees(coverage),
        float(circle.rms_residual_mm or 0.0),
        float(circle.max_residual_mm or 0.0),
        len(points),
    )
