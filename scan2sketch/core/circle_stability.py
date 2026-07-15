"""Repeatable circle measurement from several independently tuned edge maps."""

from __future__ import annotations

from dataclasses import dataclass
import math

from .models import CircleMM, PointMM
from .primitive_fitting import refine_circle


@dataclass(frozen=True)
class CircleCandidate:
    name: str
    circle: CircleMM
    sample_count: int
    angular_coverage: float


@dataclass(frozen=True)
class CircleStabilityResult:
    circle: CircleMM
    candidates: list[CircleCandidate]
    center_range_mm: float
    radius_range_mm: float
    boundary_rms_range_mm: float
    boundary_p95_range_mm: float
    boundary_max_range_mm: float
    minimum_angular_coverage: float
    sector_max_ranges_mm: list[float]
    stable_for_review: bool


def _coverage(np, xs, ys, center_x, center_y, bins=36):
    angles = np.arctan2(ys - center_y, xs - center_x) % (2.0 * math.pi)
    occupied = np.unique(np.floor(angles / (2.0 * math.pi) * bins).astype(int))
    return float(len(occupied) / bins)


def _one_sample_per_angle(np, xs, ys, center_x, center_y, target_radius, bins=72):
    """Avoid mixing several concentric material/thread edges in one circle fit."""
    angles = np.arctan2(ys - center_y, xs - center_x) % (2.0 * math.pi)
    distances = np.hypot(xs - center_x, ys - center_y)
    bin_indices = np.floor(angles / (2.0 * math.pi) * bins).astype(int)
    selected = []
    for bin_index in np.unique(bin_indices):
        members = np.flatnonzero(bin_indices == bin_index)
        best = members[np.argmin(np.abs(distances[members] - target_radius))]
        selected.append(int(best))
    return xs[selected], ys[selected]


def analyze_circle_stability(cv2, np, image, bbox, calibration, initial):
    """Refit a circle on multiple edge variants and quantify their disagreement."""
    x, y, width, height = [int(value) for value in bbox]
    roi = image[y : y + height, x : x + width]
    gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
    local_center_x = initial.center.x_mm / calibration.mm_per_pixel - x
    local_center_y = image.shape[0] - 1 - initial.center.y_mm / calibration.mm_per_pixel - y
    initial_radius_px = initial.radius_mm / calibration.mm_per_pixel
    variants = [
        (0.8, 35, 90),
        (0.8, 55, 130),
        (1.2, 45, 110),
        (1.2, 65, 150),
        (1.6, 50, 120),
        (1.6, 80, 180),
    ]
    candidates = []
    annulus_px = max(2.5, initial_radius_px * 0.12)
    for sigma, low, high in variants:
        blurred = cv2.GaussianBlur(gray, (0, 0), sigma)
        edges = cv2.Canny(blurred, low, high)
        edge_y, edge_x = np.nonzero(edges)
        distances = np.hypot(edge_x - local_center_x, edge_y - local_center_y)
        keep = np.abs(distances - initial_radius_px) <= annulus_px
        selected_x = edge_x[keep].astype(float)
        selected_y = edge_y[keep].astype(float)
        selected_x, selected_y = _one_sample_per_angle(
            np,
            selected_x,
            selected_y,
            local_center_x,
            local_center_y,
            initial_radius_px,
        )
        if len(selected_x) < 24:
            continue
        coverage = _coverage(
            np, selected_x, selected_y, local_center_x, local_center_y
        )
        if coverage < 0.60:
            continue
        points = [
            PointMM(
                (x + px) * calibration.mm_per_pixel,
                (image.shape[0] - 1 - (y + py)) * calibration.mm_per_pixel,
            )
            for px, py in zip(selected_x, selected_y)
        ]
        fitted = refine_circle(points, initial)
        fitted_local_x = fitted.center.x_mm / calibration.mm_per_pixel - x
        fitted_local_y = image.shape[0] - 1 - fitted.center.y_mm / calibration.mm_per_pixel - y
        fitted_coverage = _coverage(
            np, selected_x, selected_y, fitted_local_x, fitted_local_y
        )
        candidates.append(
            CircleCandidate(
                f"Canny sigma={sigma:.1f} {low}/{high}",
                fitted,
                len(points),
                fitted_coverage,
            )
        )
    if len(candidates) < 3:
        raise ValueError("Zu wenige rundum beobachtete Lochkanten fuer einen Stabilitaetstest.")

    centers = np.array(
        [[candidate.circle.center.x_mm, candidate.circle.center.y_mm] for candidate in candidates]
    )
    radii = np.array([candidate.circle.radius_mm for candidate in candidates])
    median_center = np.median(centers, axis=0)
    median_radius = float(np.median(radii))
    center_distance = np.linalg.norm(centers - median_center, axis=1)
    radius_distance = np.abs(radii - median_radius)
    center_limit = max(0.10, float(np.median(center_distance)) * 3.0)
    radius_limit = max(0.10, float(np.median(radius_distance)) * 3.0)
    clustered = [
        candidate
        for candidate, center_error, radius_error in zip(
            candidates, center_distance, radius_distance
        )
        if center_error <= center_limit and radius_error <= radius_limit
    ]
    if len(clustered) < 3:
        raise ValueError("Die Lochkandidaten bilden keinen stabilen Kreiscluster.")

    centers = np.array(
        [[candidate.circle.center.x_mm, candidate.circle.center.y_mm] for candidate in clustered]
    )
    radii = np.array([candidate.circle.radius_mm for candidate in clustered])
    angles = np.linspace(0.0, 2.0 * math.pi, 360, endpoint=False)
    boundaries = np.stack(
        [
            np.column_stack(
                (
                    center[0] + radius * np.cos(angles),
                    center[1] + radius * np.sin(angles),
                )
            )
            for center, radius in zip(centers, radii)
        ]
    )
    mean_center = centers.mean(axis=0)
    directions = np.column_stack((np.cos(angles), np.sin(angles)))
    radial_positions = np.einsum("cai,ai->ca", boundaries - mean_center, directions)
    ranges = radial_positions.max(axis=0) - radial_positions.min(axis=0)
    sector_ranges = [float(np.max(chunk)) for chunk in np.array_split(ranges, 12)]
    center_range = float(np.max(np.linalg.norm(centers[:, None] - centers[None, :], axis=2)))
    radius_range = float(np.max(radii) - np.min(radii))
    rms_range = float(np.sqrt(np.mean(ranges**2)))
    p95_range = float(np.percentile(ranges, 95))
    max_range = float(np.max(ranges))
    minimum_coverage = min(candidate.angular_coverage for candidate in clustered)
    representative = min(
        clustered,
        key=lambda candidate: (
            candidate.circle.rms_residual_mm
            if candidate.circle.rms_residual_mm is not None
            else float("inf"),
            candidate.circle.max_residual_mm
            if candidate.circle.max_residual_mm is not None
            else float("inf"),
            abs(candidate.circle.radius_mm - float(np.median(radii)))
            + math.hypot(
                candidate.circle.center.x_mm - float(np.median(centers[:, 0])),
                candidate.circle.center.y_mm - float(np.median(centers[:, 1])),
            )
        ),
    ).circle
    stable = (
        len(clustered) >= 3
        and minimum_coverage >= 0.70
        and center_range <= 0.20
        and radius_range <= 0.15
        and rms_range <= 0.12
        and p95_range <= 0.18
        and max_range <= 0.25
    )
    return CircleStabilityResult(
        representative,
        clustered,
        center_range,
        radius_range,
        rms_range,
        p95_range,
        max_range,
        minimum_coverage,
        sector_ranges,
        stable,
    )
