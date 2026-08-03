"""Automatic millimetre-grid detection for scanner calibration sheets."""

from __future__ import annotations

from dataclasses import dataclass
import math

from .distortion_calibration import build_distortion_map


@dataclass(frozen=True)
class GridDetection:
    vertical_lines_px: tuple[float, ...]
    horizontal_lines_px: tuple[float, ...]
    spacing_x_px: float
    spacing_y_px: float
    spacing_rms_x_px: float
    spacing_rms_y_px: float
    intersections_px: tuple[tuple[float, float], ...]
    estimated_tilt_deg: float
    accepted: bool
    reason: str


def _cluster_projection_peaks(np, projection, minimum_strength, merge_distance_px):
    indices = np.flatnonzero(projection >= minimum_strength)
    if not len(indices):
        return ()
    groups = [[int(indices[0])]]
    for value in indices[1:]:
        if int(value) - groups[-1][-1] <= merge_distance_px:
            groups[-1].append(int(value))
        else:
            groups.append([int(value)])
    centers = []
    for group in groups:
        weights = projection[group].astype("float64")
        centers.append(
            float(np.average(np.asarray(group, dtype="float64"), weights=weights))
        )
    return tuple(centers)


def _spacing_statistics(np, positions, expected_spacing=None):
    if len(positions) < 3:
        return 0.0, float("inf")
    values = np.asarray(positions, dtype="float64")
    indices = (
        np.rint((values - values[0]) / float(expected_spacing))
        if expected_spacing is not None and expected_spacing > 0
        else np.arange(len(values), dtype="float64")
    )
    if len(np.unique(indices)) != len(indices):
        grouped = {}
        for index, value in zip(indices.astype(int), values):
            grouped.setdefault(index, []).append(float(value))
        indices = np.asarray(sorted(grouped), dtype="float64")
        values = np.asarray(
            [np.median(grouped[int(index)]) for index in indices],
            dtype="float64",
        )
    slope, intercept = np.polyfit(indices, values, 1)
    spacing = float(slope)
    index_steps = np.diff(indices)
    differences = np.diff(values) / np.maximum(index_steps, 1.0)
    inliers = differences[
        np.abs(differences - spacing) <= max(1.5, spacing * 0.25)
    ]
    rms = (
        float(np.sqrt(np.mean((inliers - spacing) ** 2)))
        if len(inliers) else float("inf")
    )
    return spacing, rms


def _lattice_indices(positions, expected_spacing):
    values = [float(value) for value in positions]
    indices = [0]
    for previous, current in zip(values, values[1:]):
        step = max(1, int(round((current - previous) / expected_spacing)))
        indices.append(indices[-1] + step)
    return indices


def _collapse_lattice_lines(np, positions, spacing):
    if len(positions) < 2 or spacing <= 0:
        return tuple(positions)
    origin = float(positions[0])
    grouped = {}
    for value in positions:
        index = int(round((float(value) - origin) / spacing))
        grouped.setdefault(index, []).append(float(value))
    return tuple(
        float(np.median(grouped[index])) for index in sorted(grouped)
    )


def detect_millimetre_grid(cv2, np, image_bgr, *, expected_dpi=None):
    analysis_scale = (
        min(1.0, 600.0 / float(expected_dpi))
        if expected_dpi else 1.0
    )
    working = (
        cv2.resize(
            image_bgr,
            None,
            fx=analysis_scale,
            fy=analysis_scale,
            interpolation=cv2.INTER_AREA,
        )
        if analysis_scale < 1.0 else image_bgr
    )
    gray = cv2.cvtColor(working, cv2.COLOR_BGR2GRAY)
    normalized = cv2.GaussianBlur(gray, (0, 0), 1.0)
    binary = cv2.adaptiveThreshold(
        normalized,
        255,
        cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
        cv2.THRESH_BINARY_INV,
        41,
        9,
    )
    # Branded graph paper often uses pale orange/red vertical lines and blue
    # horizontal emphasis lines. Their luminance can be close to white while
    # chroma remains strong, so combine luminance and saturation evidence.
    saturation = cv2.cvtColor(working, cv2.COLOR_BGR2HSV)[..., 1]
    _threshold, chroma = cv2.threshold(
        saturation, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU
    )
    chroma = cv2.morphologyEx(
        chroma,
        cv2.MORPH_OPEN,
        cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3)),
    )
    binary = cv2.bitwise_or(binary, chroma)
    tilt_scale = min(1.0, 1600.0 / max(binary.shape))
    tilt_binary = (
        cv2.resize(
            binary,
            None,
            fx=tilt_scale,
            fy=tilt_scale,
            interpolation=cv2.INTER_AREA,
        )
        if tilt_scale < 1.0 else binary
    )
    edges = cv2.Canny(tilt_binary, 60, 160)
    hough_lines = cv2.HoughLinesP(
        edges,
        1,
        np.pi / 1800.0,
        threshold=max(40, min(tilt_binary.shape) // 8),
        minLineLength=max(60, min(tilt_binary.shape) // 5),
        maxLineGap=12,
    )
    tilt_samples = []
    if hough_lines is not None:
        for x0, y0, x1, y1 in np.asarray(hough_lines).reshape(-1, 4):
            angle = math.degrees(math.atan2(y1 - y0, x1 - x0))
            residual = ((angle + 45.0) % 90.0) - 45.0
            if abs(residual) <= 5.0:
                tilt_samples.append(residual)
    estimated_tilt = (
        float(np.median(tilt_samples)) if tilt_samples else float("inf")
    )
    expected_spacing = (
        float(expected_dpi) * analysis_scale / 25.4
        if expected_dpi else min(working.shape[:2]) / 210.0
    )
    horizontal_kernel = cv2.getStructuringElement(
        cv2.MORPH_RECT, (max(9, int(round(expected_spacing * 5))), 1)
    )
    vertical_kernel = cv2.getStructuringElement(
        cv2.MORPH_RECT, (1, max(9, int(round(expected_spacing * 5))))
    )
    horizontal = cv2.morphologyEx(binary, cv2.MORPH_OPEN, horizontal_kernel)
    vertical = cv2.morphologyEx(binary, cv2.MORPH_OPEN, vertical_kernel)
    vertical_projection = np.count_nonzero(vertical, axis=0)
    horizontal_projection = np.count_nonzero(horizontal, axis=1)
    vertical_lines = _cluster_projection_peaks(
        np,
        vertical_projection,
        max(8, working.shape[0] * 0.18),
        max(1, int(round(expected_spacing * 0.18))),
    )
    horizontal_lines = _cluster_projection_peaks(
        np,
        horizontal_projection,
        max(8, working.shape[1] * 0.18),
        max(1, int(round(expected_spacing * 0.18))),
    )
    border_margin = max(3.0, expected_spacing * 1.5)
    vertical_lines = tuple(
        value for value in vertical_lines
        if border_margin < value < working.shape[1] - border_margin
    )
    horizontal_lines = tuple(
        value for value in horizontal_lines
        if border_margin < value < working.shape[0] - border_margin
    )
    inverse_scale = 1.0 / analysis_scale
    vertical_lines = tuple(value * inverse_scale for value in vertical_lines)
    horizontal_lines = tuple(value * inverse_scale for value in horizontal_lines)
    expected_full_spacing = expected_spacing / analysis_scale
    spacing_x, rms_x = _spacing_statistics(
        np, vertical_lines, expected_full_spacing
    )
    spacing_y, rms_y = _spacing_statistics(
        np, horizontal_lines, expected_full_spacing
    )
    vertical_lines = _collapse_lattice_lines(np, vertical_lines, spacing_x)
    horizontal_lines = _collapse_lattice_lines(np, horizontal_lines, spacing_y)
    spacing_x, rms_x = _spacing_statistics(
        np, vertical_lines, expected_full_spacing
    )
    spacing_y, rms_y = _spacing_statistics(
        np, horizontal_lines, expected_full_spacing
    )
    intersections = tuple(
        (x, y) for y in horizontal_lines for x in vertical_lines
    )
    enough = len(vertical_lines) >= 8 and len(horizontal_lines) >= 8
    regular = (
        enough
        and rms_x <= max(0.35, spacing_x * 0.08)
        and rms_y <= max(0.35, spacing_y * 0.08)
        and abs(estimated_tilt) <= 0.12
    )
    return GridDetection(
        vertical_lines,
        horizontal_lines,
        spacing_x,
        spacing_y,
        rms_x,
        rms_y,
        intersections,
        estimated_tilt,
        regular,
        "accepted" if regular else "grid-not-regular-enough",
    )


def distortion_map_from_grid(
    detection, *, image_size_px, spacing_mm=1.0, map_spacing_mm=5.0
):
    if not detection.accepted:
        raise ValueError("Das erkannte Raster ist nicht regelmäßig genug.")
    measured = []
    reference = []
    stride = max(1, int(round(map_spacing_mm / spacing_mm)))
    nominal_scale = 0.5 * (
        spacing_mm / detection.spacing_x_px
        + spacing_mm / detection.spacing_y_px
    )

    def indexed_support(lines, fitted_spacing):
        assigned = _lattice_indices(lines, fitted_spacing)
        representatives = {
            int(index): float(value) for index, value in zip(assigned, lines)
        }
        indices = sorted(representatives)

        def line_fit(active):
            mean_index = sum(active) / len(active)
            mean_value = sum(representatives[index] for index in active) / len(active)
            denominator = sum((index - mean_index) ** 2 for index in active)
            slope = sum(
                (index - mean_index)
                * (representatives[index] - mean_value)
                for index in active
            ) / max(denominator, 1e-12)
            return slope, mean_value - slope * mean_index

        active = indices
        for _iteration in range(3):
            slope, intercept = line_fit(active)
            threshold_px = max(3.0, fitted_spacing * 0.20)
            filtered = [
                index for index in active
                if abs(
                    representatives[index] - (intercept + slope * index)
                ) <= threshold_px
            ]
            if len(filtered) < 8 or len(filtered) == len(active):
                break
            active = filtered
        slope, intercept = line_fit(active)
        indices = active
        selected = [
            (index, representatives[index], intercept + slope * index)
            for index in indices
            if index % stride == 0
        ]
        for index in (indices[0], indices[-1]):
            candidate = (index, representatives[index], intercept + slope * index)
            if candidate not in selected:
                selected.append(candidate)
        return sorted(selected)

    selected_y = indexed_support(
        detection.horizontal_lines_px, detection.spacing_y_px
    )
    selected_x = indexed_support(
        detection.vertical_lines_px, detection.spacing_x_px
    )
    for y_index, y_px, predicted_y_px in selected_y:
        for x_index, x_px, predicted_x_px in selected_x:
            measured.append((x_px, y_px))
            reference.append(
                (
                    predicted_x_px * nominal_scale,
                    predicted_y_px * nominal_scale,
                )
            )
    # Reference coordinates are relative to the first visible grid crossing.
    return build_distortion_map(
        measured,
        reference,
        mm_per_pixel=nominal_scale,
        image_size_px=image_size_px,
    ), nominal_scale
