"""Multi-strategy segmentation stability analysis for OpenCV prototypes."""

from __future__ import annotations

from dataclasses import dataclass
import math


@dataclass
class MaskCandidate:
    name: str
    family: str
    mask: object
    area_px: int


@dataclass
class StabilityResult:
    roi_bgr: object
    roi_origin_px: tuple[int, int]
    candidates: list[MaskCandidate]
    consensus_mask: object
    certain_foreground: object
    uncertain_band: object
    center_roi_px: tuple[float, float]
    radial_rms_range_px: float
    radial_p95_range_px: float
    radial_max_range_px: float
    per_angle_ranges_px: object
    boundary_rms_disagreement_px: float
    boundary_p95_disagreement_px: float
    boundary_max_disagreement_px: float


def _boundary_disagreement(cv2, np, candidates):
    """Symmetric contour-to-contour distances, valid for concave/non-star shapes."""
    # These values are diagnostics, not the final material edge.  Building one
    # float distance map per full-resolution candidate can consume several GB
    # for a 1200-dpi ruler.  Measure on a bounded working grid and convert the
    # distances back to source pixels.
    shapes = [getattr(candidate.mask, "shape", ()) for candidate in candidates]
    maximum_dimension = max(
        (max(shape[:2]) for shape in shapes if len(shape) >= 2), default=0
    )
    working_scale = min(1.0, 1600.0 / maximum_dimension) if maximum_dimension else 1.0
    boundaries = []
    samples = []
    for candidate in candidates:
        mask = np.asarray(candidate.mask)
        if mask.ndim != 2 or mask.size == 0:
            continue
        mask = np.ascontiguousarray((mask > 0).astype("uint8") * 255)
        if working_scale < 1.0:
            mask = cv2.resize(
                mask,
                (
                    max(1, round(mask.shape[1] * working_scale)),
                    max(1, round(mask.shape[0] * working_scale)),
                ),
                interpolation=cv2.INTER_NEAREST,
            )
        contours, _ = cv2.findContours(
            mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE
        )
        if not contours:
            continue
        contour = max(contours, key=cv2.contourArea)
        boundary = np.zeros_like(mask, dtype="uint8")
        cv2.drawContours(boundary, [contour], -1, 255, 1)
        points = contour[:, 0, :]
        stride = max(1, len(points) // 1200)
        boundaries.append(boundary)
        samples.append(points[::stride])
    if len(boundaries) < 2:
        return 0.0, 0.0, 0.0
    distances = []
    distance_maps = [
        cv2.distanceTransform(
            np.ascontiguousarray(255 - boundary), cv2.DIST_L2, 3
        )
        for boundary in boundaries
    ]
    for first in range(len(boundaries)):
        for second in range(first + 1, len(boundaries)):
            first_points = samples[first]
            second_points = samples[second]
            distances.extend(
                distance_maps[second][first_points[:, 1], first_points[:, 0]].tolist()
            )
            distances.extend(
                distance_maps[first][second_points[:, 1], second_points[:, 0]].tolist()
            )
    values = np.asarray(distances, dtype=float) / working_scale
    return (
        float(np.sqrt(np.mean(values**2))),
        float(np.percentile(values, 95)),
        float(np.max(values)),
    )


def _select_near_component(cv2, np, raw_mask, seed, expected_area):
    mask = cv2.morphologyEx(
        raw_mask.astype("uint8"),
        cv2.MORPH_CLOSE,
        cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5)),
    )
    mask = cv2.morphologyEx(
        mask,
        cv2.MORPH_OPEN,
        cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3)),
    )
    count, labels, stats, centroids = cv2.connectedComponentsWithStats(mask)
    choices = []
    for index in range(1, count):
        area = int(stats[index, cv2.CC_STAT_AREA])
        if area < max(30, expected_area * 0.15) or area > expected_area * 3.0:
            continue
        distance = float(np.linalg.norm(centroids[index] - np.array(seed)))
        choices.append((distance + abs(area - expected_area) / expected_area * 12.0, index))
    if not choices:
        return None
    _score, selected = min(choices)
    component = (labels == selected).astype("uint8") * 255
    contours, _ = cv2.findContours(component, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    if not contours:
        return None
    filled = np.zeros_like(component)
    cv2.drawContours(filled, [max(contours, key=cv2.contourArea)], -1, 255, -1)
    return filled


def _radial_extent(np, mask, center, angle_count=360):
    height, width = mask.shape
    maximum = int(math.ceil(math.hypot(width, height)))
    distances = np.arange(maximum, dtype=float)
    result = np.zeros(angle_count, dtype=float)
    for index, angle in enumerate(np.linspace(0.0, 2.0 * math.pi, angle_count, endpoint=False)):
        xs = np.rint(center[0] + distances * math.cos(angle)).astype(int)
        ys = np.rint(center[1] + distances * math.sin(angle)).astype(int)
        valid = (xs >= 0) & (xs < width) & (ys >= 0) & (ys < height)
        xs = xs[valid]
        ys = ys[valid]
        foreground = np.flatnonzero(mask[ys, xs] > 0)
        result[index] = float(foreground[-1]) if len(foreground) else 0.0
    return result


def analyze_stability(cv2, np, image, bbox, centroid, expected_area):
    x, y, width, height = [int(value) for value in bbox]
    # A percentage of the longest side is disastrous for ruler-like objects:
    # a 200 mm part would add thousands of irrelevant columns at 1200 dpi.
    # The refinement only needs a local band outside the selected component.
    margin = max(24, min(256, round(max(width, height) * 0.35)))
    left = max(0, x - margin)
    top = max(0, y - margin)
    right = min(image.shape[1], x + width + margin)
    bottom = min(image.shape[0], y + height + margin)
    roi = image[top:bottom, left:right].copy()
    seed = (float(centroid[0] - left), float(centroid[1] - top))
    hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
    lab = cv2.cvtColor(roi, cv2.COLOR_BGR2LAB).astype("float32")
    gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY).astype("float32")
    border = np.concatenate((lab[0], lab[-1], lab[:, 0], lab[:, -1]), axis=0)
    background_lab = np.median(border, axis=0)
    gray_border = np.concatenate((gray[0], gray[-1], gray[:, 0], gray[:, -1]))
    background_gray = float(np.median(gray_border))
    delta_e = np.linalg.norm(lab - background_lab, axis=2)
    darkness = background_gray - gray

    raw_candidates = []
    for threshold in (18, 25, 32, 39, 46, 53):
        raw_candidates.append((f"Sättigung > {threshold}", "saturation", hsv[:, :, 1] > threshold))
    for threshold in (12, 18, 24, 30, 36, 42):
        raw_candidates.append((f"Farbabstand > {threshold}", "color-distance", delta_e > threshold))
    for threshold in (12, 20, 28, 36, 44, 52):
        raw_candidates.append((f"Dunkler als Hintergrund > {threshold}", "darkness", darkness > threshold))

    candidates = []
    for name, family, raw in raw_candidates:
        selected = _select_near_component(cv2, np, raw * 255, seed, expected_area)
        if selected is None:
            continue
        area = int(np.count_nonzero(selected))
        candidates.append(MaskCandidate(name, family, selected, area))
    if len(candidates) < 3:
        raise ValueError("Zu wenige vergleichbare Segmentierungskandidaten.")
    stack = np.stack([candidate.mask > 0 for candidate in candidates], axis=0)
    votes = stack.sum(axis=0)
    consensus = (votes >= math.ceil(len(candidates) / 2)).astype("uint8") * 255
    certain = (votes == len(candidates)).astype("uint8") * 255
    uncertain = ((votes > 0) & (votes < len(candidates))).astype("uint8") * 255
    extents = np.stack(
        [_radial_extent(np, candidate.mask, seed) for candidate in candidates], axis=0
    )
    ranges = extents.max(axis=0) - extents.min(axis=0)
    boundary_rms, boundary_p95, boundary_max = _boundary_disagreement(
        cv2, np, candidates
    )
    return StabilityResult(
        roi_bgr=roi,
        roi_origin_px=(left, top),
        candidates=candidates,
        consensus_mask=consensus,
        certain_foreground=certain,
        uncertain_band=uncertain,
        center_roi_px=seed,
        radial_rms_range_px=float(np.sqrt(np.mean(ranges**2))),
        radial_p95_range_px=float(np.percentile(ranges, 95)),
        radial_max_range_px=float(np.max(ranges)),
        per_angle_ranges_px=ranges,
        boundary_rms_disagreement_px=boundary_rms,
        boundary_p95_disagreement_px=boundary_p95,
        boundary_max_disagreement_px=boundary_max,
    )


def analyze_grabcut_stability(cv2, np, initial: StabilityResult):
    """Refine foreground with several GrabCut initializations and reject area outliers."""
    roi = initial.roi_bgr
    original_height, original_width = roi.shape[:2]
    maximum_working_dimension = 700
    working_scale = min(
        1.0,
        maximum_working_dimension / max(original_height, original_width),
    )
    if working_scale < 1.0:
        working_roi = cv2.resize(
            roi,
            (
                max(1, round(original_width * working_scale)),
                max(1, round(original_height * working_scale)),
            ),
            interpolation=cv2.INTER_AREA,
        )
    else:
        working_roi = roi
    seed = initial.center_roi_px
    hsv = cv2.cvtColor(working_roi, cv2.COLOR_BGR2HSV)
    lab = cv2.cvtColor(working_roi, cv2.COLOR_BGR2LAB).astype("float32")
    initial_mask = initial.consensus_mask
    if working_scale < 1.0:
        initial_mask = cv2.resize(
            initial_mask,
            (working_roi.shape[1], working_roi.shape[0]),
            interpolation=cv2.INTER_NEAREST,
        )
    spatial_probable = cv2.dilate(
        initial_mask,
        cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (11, 11)),
    ) > 0
    spatial_certain = cv2.erode(
        initial_mask,
        cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5)),
    ) > 0
    border = np.concatenate((lab[0], lab[-1], lab[:, 0], lab[:, -1]), axis=0)
    background_lab = np.median(border, axis=0)
    delta_e = np.linalg.norm(lab - background_lab, axis=2)
    parameter_sets = [
        (14, 42, 14, 24),
        (18, 46, 18, 28),
        (22, 50, 20, 30),
        (25, 55, 22, 34),
        (20, 60, 24, 38),
        (28, 64, 26, 40),
    ]
    generated = []
    for saturation_probable, saturation_certain, color_probable, color_certain in parameter_sets:
        labels = np.full(working_roi.shape[:2], cv2.GC_BGD, dtype="uint8")
        appearance_probable = (
            (hsv[:, :, 1] > saturation_probable) | (delta_e > color_probable)
        )
        labels[spatial_probable] = cv2.GC_PR_FGD
        labels[
            spatial_certain
            & (
                ((hsv[:, :, 1] > saturation_certain) & (delta_e > color_certain))
                | appearance_probable
            )
        ] = cv2.GC_FGD
        labels[:8, :] = cv2.GC_BGD
        labels[-8:, :] = cv2.GC_BGD
        labels[:, :8] = cv2.GC_BGD
        labels[:, -8:] = cv2.GC_BGD
        background_model = np.zeros((1, 65), dtype="float64")
        foreground_model = np.zeros((1, 65), dtype="float64")
        cv2.grabCut(
            working_roi,
            labels,
            None,
            background_model,
            foreground_model,
            6,
            cv2.GC_INIT_WITH_MASK,
        )
        foreground = np.where(
            (labels == cv2.GC_FGD) | (labels == cv2.GC_PR_FGD), 255, 0
        ).astype("uint8")
        if working_scale < 1.0:
            foreground = cv2.resize(
                foreground,
                (original_width, original_height),
                interpolation=cv2.INTER_NEAREST,
            )
        foreground = cv2.morphologyEx(
            foreground,
            cv2.MORPH_CLOSE,
            cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5)),
        )
        contours, _ = cv2.findContours(
            foreground, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE
        )
        if not contours:
            continue
        contour = max(contours, key=cv2.contourArea)
        filled = np.zeros_like(foreground)
        cv2.drawContours(filled, [contour], -1, 255, -1)
        area = int(np.count_nonzero(filled))
        generated.append(
            MaskCandidate(
                name=(
                    f"GrabCut S{ saturation_probable }/{ saturation_certain } "
                    f"C{ color_probable }/{ color_certain }"
                ),
                family="grabcut",
                mask=filled,
                area_px=area,
            )
        )
    if len(generated) < 3:
        raise ValueError("Zu wenige GrabCut-Kandidaten erzeugt.")
    median_area = float(np.median([candidate.area_px for candidate in generated]))
    candidates = [
        candidate
        for candidate in generated
        if abs(candidate.area_px - median_area) / median_area <= 0.15
    ]
    if len(candidates) < 3:
        raise ValueError("GrabCut-Kandidaten bilden keinen stabilen Flächencluster.")
    stack = np.stack([candidate.mask > 0 for candidate in candidates], axis=0)
    votes = stack.sum(axis=0)
    consensus = (votes >= math.ceil(len(candidates) / 2)).astype("uint8") * 255
    certain = (votes == len(candidates)).astype("uint8") * 255
    uncertain = ((votes > 0) & (votes < len(candidates))).astype("uint8") * 255
    extents = np.stack(
        [_radial_extent(np, candidate.mask, seed) for candidate in candidates], axis=0
    )
    ranges = extents.max(axis=0) - extents.min(axis=0)
    boundary_rms, boundary_p95, boundary_max = _boundary_disagreement(
        cv2, np, candidates
    )
    return StabilityResult(
        roi_bgr=roi,
        roi_origin_px=initial.roi_origin_px,
        candidates=candidates,
        consensus_mask=consensus,
        certain_foreground=certain,
        uncertain_band=uncertain,
        center_roi_px=seed,
        radial_rms_range_px=float(np.sqrt(np.mean(ranges**2))),
        radial_p95_range_px=float(np.percentile(ranges, 95)),
        radial_max_range_px=float(np.max(ranges)),
        per_angle_ranges_px=ranges,
        boundary_rms_disagreement_px=boundary_rms,
        boundary_p95_disagreement_px=boundary_p95,
        boundary_max_disagreement_px=boundary_max,
    )
