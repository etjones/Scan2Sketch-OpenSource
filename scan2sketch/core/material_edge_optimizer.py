"""Metrology-oriented material-edge refinement independent of segmentation.

Segmentation supplies a region of interest and topology.  This module samples
the original pixels again and chooses a globally consistent physical edge.  It
deliberately contains no FreeCAD, SAM, or UI dependencies.
"""

from __future__ import annotations

from dataclasses import dataclass
import math
import itertools


@dataclass(frozen=True)
class EdgeCandidate:
    offset_mm: float
    score: float
    contrast: float
    scale_support: int
    uncertainty_mm: float
    profile_width_mm: float = 0.0
    sustained_contrast: float = 0.0
    outside_uniformity: float = 0.0
    inside_uniformity: float = 0.0
    polarity_confidence: float = 0.0


@dataclass(frozen=True)
class RectangleEdgeResult:
    mask: object
    corners_px: tuple
    selected: tuple
    alternatives: tuple
    confidence: float
    accepted: bool
    reason: str


@dataclass(frozen=True)
class RadialEdgeResult:
    center_px: tuple
    radius_px: float
    selected: EdgeCandidate | None
    alternatives: tuple
    accepted: bool
    reason: str


def _linear_luminance(np, bgr):
    rgb = bgr[..., ::-1].astype("float32") / 255.0
    linear = np.where(rgb <= 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4)
    return (linear[..., 0] * 0.2126 + linear[..., 1] * 0.7152 + linear[..., 2] * 0.0722)


def _line_intersection(np, a0, a1, b0, b1):
    da, db = a1 - a0, b1 - b0
    cross = float(da[0] * db[1] - da[1] * db[0])
    if abs(cross) < 1e-9:
        return None
    delta = b0 - a0
    t = float(delta[0] * db[1] - delta[1] * db[0]) / cross
    return a0 + da * t


def _candidate_peaks(cv2, np, offsets_mm, profile, mm_per_pixel):
    """Return persistent dark-going edge candidates from a robust side profile."""
    candidates = []
    scale_gradients = []
    # Physical scales, converted only at this boundary. The lowest useful
    # sigma is bounded to avoid a different algorithm at 300 and 1200 dpi.
    for scale_mm in (0.025, 0.060, 0.140, 0.260):
        sigma = max(0.65, scale_mm / mm_per_pixel)
        radius = max(2, int(math.ceil(3.0 * sigma)))
        kernel = radius * 2 + 1
        smooth = cv2.GaussianBlur(profile[None, :].astype("float32"), (kernel, 1), sigma)[0]
        scale_gradients.append(-np.gradient(smooth, offsets_mm))
    base = scale_gradients[1]
    positive = base[base > 0]
    threshold = max(float(np.percentile(positive, 45)) if positive.size else 0.0, 0.01)
    indices = [
        index for index in range(2, len(base) - 2)
        if base[index] >= threshold and base[index] >= base[index - 1]
        and base[index] >= base[index + 1]
    ]
    window = max(2, int(round(0.12 / max(mm_per_pixel, 1e-9))))
    for index in indices:
        before = profile[max(0, index - window):index]
        after = profile[index + 1:min(len(profile), index + window + 1)]
        if not len(before) or not len(after):
            continue
        contrast = float(np.median(before) - np.median(after))
        if contrast <= 0:
            continue
        support = sum(
            bool(np.max(gradient[max(0, index - window // 2):index + window // 2 + 1]) > threshold * 0.45)
            for gradient in scale_gradients
        )
        # A physical material transition normally persists across scale and
        # has a sustained darker region inside. Broad halos score lower.
        inner_end = min(len(profile), index + max(window * 3, 3))
        sustained = float(np.median(before) - np.median(profile[index + 1:inner_end]))
        sharpness = float(base[index]) * mm_per_pixel
        peak = float(base[index])
        half_peak = peak * 0.5
        left = index
        right = index
        while left > 0 and base[left - 1] >= half_peak:
            left -= 1
        while right + 1 < len(base) and base[right + 1] >= half_peak:
            right += 1
        profile_width_mm = float(
            max(mm_per_pixel * 0.5, offsets_mm[right] - offsets_mm[left])
        )
        outside_region = profile[max(0, index - window * 3):index]
        inside_region = profile[index + 1:min(len(profile), index + window * 3 + 1)]
        outside_uniformity = float(
            1.0 / (1.0 + 25.0 * np.std(outside_region))
        ) if len(outside_region) >= 3 else 0.0
        inside_uniformity = float(
            1.0 / (1.0 + 25.0 * np.std(inside_region))
        ) if len(inside_region) >= 3 else 0.0
        reverse_energy = float(max(0.0, -np.min(base[max(0, left - window):min(len(base), right + window + 1)])))
        polarity_confidence = float(
            peak / max(peak + reverse_energy, 1e-9)
        )
        score = max(0.0, contrast) * (0.55 + 0.15 * support) + 0.25 * max(0.0, sustained) + 0.10 * sharpness
        # Global line/circle fitting averages many profiles. Report a
        # localization estimate based on the observed transition width and
        # contrast instead of treating every 1200-dpi candidate as ±0.25 mm.
        uncertainty = max(
            mm_per_pixel * 0.35,
            min(
                0.12,
                profile_width_mm * 0.25
                + mm_per_pixel / (1.0 + contrast * 20.0),
            ),
        )
        candidates.append(EdgeCandidate(
            float(offsets_mm[index]),
            score,
            contrast,
            support,
            uncertainty,
            profile_width_mm,
            sustained,
            outside_uniformity,
            inside_uniformity,
            polarity_confidence,
        ))
    candidates.sort(key=lambda item: item.score, reverse=True)
    return candidates


def _select_coupled_rectangle_edges(alternatives):
    """Select four side bands jointly instead of taking four local maxima."""
    pools = [tuple(side[:5]) for side in alternatives]
    best = None
    for combination in itertools.product(*pools):
        data_cost = 0.0
        for side, candidate in zip(pools, combination):
            peak = max(item.score for item in side)
            data_cost += 1.0 - candidate.score / max(peak, 1e-9)
            data_cost += 0.08 * candidate.uncertainty_mm / 0.10
            if candidate.offset_mm < -0.05:
                data_cost += 0.35 * min(2.0, abs(candidate.offset_mm) / 0.35)
        # Opposite faces of one flat technical part normally expose the same
        # physical transition band. This suppresses choosing a shadow on one
        # side and the material edge on the other.
        coupling = (
            abs(combination[0].offset_mm - combination[2].offset_mm)
            + abs(combination[1].offset_mm - combination[3].offset_mm)
        ) / 0.35
        cost = data_cost + 0.32 * coupling
        if best is None or cost < best[0]:
            best = (cost, combination)
    return tuple(best[1])


def refine_rectangular_material_edge(
    cv2, np, image_bgr, coarse_mask, *, mm_per_pixel, search_outside_mm=0.65,
    search_inside_mm=1.50,
):
    """Refine a rectangle-like object using four globally coupled side fits.

    Positive offsets point into the coarse mask.  The returned contour remains
    a true four-sided polygon; local scratches therefore cannot create wiggles.
    """
    contours, _ = cv2.findContours(coarse_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    if not contours:
        return RectangleEdgeResult(coarse_mask.copy(), (), (), (), 0.0, False, "no-contour")
    contour = max(contours, key=cv2.contourArea)
    area = float(cv2.contourArea(contour))
    rect = cv2.minAreaRect(contour)
    box = cv2.boxPoints(rect).astype("float64")
    box_area = max(float(rect[1][0] * rect[1][1]), 1.0)
    rectangularity = area / box_area
    approx = cv2.approxPolyDP(contour, 0.012 * cv2.arcLength(contour, True), True)
    if rectangularity < 0.82 or not (4 <= len(approx) <= 8):
        return RectangleEdgeResult(coarse_mask.copy(), tuple(map(tuple, box)), (), (), 0.0, False, "not-rectangle-like")

    center = np.asarray(rect[0], dtype="float64")
    luminance = _linear_luminance(np, image_bgr)
    step_px = 0.5
    offsets_px = np.arange(-search_outside_mm / mm_per_pixel, search_inside_mm / mm_per_pixel + step_px, step_px)
    offsets_mm = offsets_px * mm_per_pixel
    selected, alternatives, shifted_lines = [], [], []
    for index in range(4):
        p0, p1 = box[index], box[(index + 1) % 4]
        vector = p1 - p0
        length = float(np.linalg.norm(vector))
        tangent = vector / max(length, 1e-9)
        midpoint = (p0 + p1) * 0.5
        inward = center - midpoint
        inward /= max(float(np.linalg.norm(inward)), 1e-9)
        sample_count = max(24, min(320, int(round(length * mm_per_pixel / 0.15))))
        along = np.linspace(0.10, 0.90, sample_count)
        origins = p0[None, :] + along[:, None] * vector[None, :]
        grid = origins[:, None, :] + inward[None, None, :] * offsets_px[None, :, None]
        sampled = cv2.remap(
            luminance, grid[..., 0].astype("float32"), grid[..., 1].astype("float32"),
            cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE,
        )
        profile = np.median(sampled, axis=0)
        candidates = _candidate_peaks(cv2, np, offsets_mm, profile, mm_per_pixel)
        if not candidates:
            return RectangleEdgeResult(coarse_mask.copy(), tuple(map(tuple, box)), tuple(selected), tuple(alternatives), 0.0, False, "missing-side-candidate")
        alternatives.append(tuple(candidates[:3]))
    selected = list(_select_coupled_rectangle_edges(alternatives))
    for index, winner in enumerate(selected):
        p0, p1 = box[index], box[(index + 1) % 4]
        midpoint = (p0 + p1) * 0.5
        inward = center - midpoint
        inward /= max(float(np.linalg.norm(inward)), 1e-9)
        shift_px = winner.offset_mm / mm_per_pixel
        shifted_lines.append((p0 + inward * shift_px, p1 + inward * shift_px))

    corners = []
    for index in range(4):
        previous = shifted_lines[(index - 1) % 4]
        current = shifted_lines[index]
        point = _line_intersection(np, previous[0], previous[1], current[0], current[1])
        if point is None:
            return RectangleEdgeResult(coarse_mask.copy(), tuple(map(tuple, box)), tuple(selected), tuple(alternatives), 0.0, False, "parallel-adjacent-lines")
        corners.append(point)
    corners_array = np.asarray(corners, dtype="float64")
    if not np.all(np.isfinite(corners_array)):
        return RectangleEdgeResult(coarse_mask.copy(), tuple(map(tuple, box)), tuple(selected), tuple(alternatives), 0.0, False, "non-finite-corners")
    refined = np.zeros_like(coarse_mask)
    cv2.fillConvexPoly(refined, np.rint(corners_array).astype("int32"), 255)
    margins = []
    for choices in alternatives:
        if len(choices) > 1:
            margins.append((choices[0].score - choices[1].score) / max(choices[0].score, 1e-9))
        else:
            margins.append(1.0)
    confidence = float(max(0.0, min(1.0, np.median(margins))))
    return RectangleEdgeResult(
        refined, tuple(map(tuple, corners_array)), tuple(selected), tuple(alternatives),
        confidence, True, "accepted",
    )


def refine_radial_material_edge(
    cv2,
    np,
    image_bgr,
    *,
    center_px,
    radius_px,
    mm_per_pixel,
    is_hole,
    search_outside_mm=0.80,
    search_inside_mm=1.50,
    angle_count=720,
):
    """Measure concentric edge bands jointly over the complete circumference.

    ``offset_mm`` is positive into material for both outside boundaries and
    holes. For an outside circle this reduces radius; for a hole it increases
    radius. The strongest candidate is returned, while all materially distinct
    alternatives remain available for chamfers, threads and reflections.
    """
    center = np.asarray(center_px, dtype="float64")
    if radius_px <= 2 or mm_per_pixel <= 0:
        return RadialEdgeResult(tuple(center), float(radius_px), None, (), False, "invalid-initial-circle")
    luminance = _linear_luminance(np, image_bgr)
    step_px = 0.5
    offsets_px = np.arange(
        -search_outside_mm / mm_per_pixel,
        search_inside_mm / mm_per_pixel + step_px,
        step_px,
    )
    offsets_mm = offsets_px * mm_per_pixel
    angles = np.linspace(0.0, 2.0 * math.pi, int(angle_count), endpoint=False)
    directions = np.column_stack((np.cos(angles), np.sin(angles)))
    radial_sign = 1.0 if is_hole else -1.0
    radii = radius_px + radial_sign * offsets_px
    grid = center[None, None, :] + directions[:, None, :] * radii[None, :, None]
    sampled = cv2.remap(
        luminance,
        grid[..., 0].astype("float32"),
        grid[..., 1].astype("float32"),
        cv2.INTER_LINEAR,
        borderMode=cv2.BORDER_REPLICATE,
    )
    # Median rejects lettering and isolated reflections. The lower quantile
    # supplies support when one illuminated half is substantially brighter.
    profile = 0.70 * np.median(sampled, axis=0) + 0.30 * np.percentile(sampled, 35, axis=0)
    candidates = _candidate_peaks(cv2, np, offsets_mm, profile, mm_per_pixel)
    if not candidates:
        return RadialEdgeResult(tuple(center), float(radius_px), None, (), False, "no-radial-edge")
    distinct = []
    for candidate in candidates:
        if any(abs(candidate.offset_mm - item.offset_mm) < 0.06 for item in distinct):
            continue
        distinct.append(candidate)
        if len(distinct) == 5:
            break
    winner = distinct[0]
    refined_radius = radius_px + radial_sign * winner.offset_mm / mm_per_pixel
    if refined_radius <= 1:
        return RadialEdgeResult(tuple(center), float(radius_px), winner, tuple(distinct), False, "collapsed-radius")
    return RadialEdgeResult(
        tuple(map(float, center)),
        float(refined_radius),
        winner,
        tuple(distinct),
        True,
        "accepted",
    )


def rank_radial_edges_by_center_stability(
    cv2,
    np,
    image_bgr,
    *,
    center_px,
    radius_px,
    mm_per_pixel,
    is_hole,
    search_outside_mm,
    search_inside_mm=1.50,
    perturbation_mm=0.12,
):
    """Keep edge bands reproduced under small plausible centre perturbations."""
    base = np.asarray(center_px, dtype="float64")
    perturbation_px = perturbation_mm / mm_per_pixel
    shifts = (
        (0.0, 0.0),
        (perturbation_px, 0.0),
        (-perturbation_px, 0.0),
        (0.0, perturbation_px),
        (0.0, -perturbation_px),
    )
    radial_sign = 1.0 if is_hole else -1.0
    observations = []
    for shift_index, (shift_x, shift_y) in enumerate(shifts):
        result = refine_radial_material_edge(
            cv2,
            np,
            image_bgr,
            center_px=base + np.asarray((shift_x, shift_y)),
            radius_px=radius_px,
            mm_per_pixel=mm_per_pixel,
            is_hole=is_hole,
            search_outside_mm=search_outside_mm,
            search_inside_mm=search_inside_mm,
        )
        for candidate in result.alternatives:
            radius_mm = (
                radius_px * mm_per_pixel
                + radial_sign * candidate.offset_mm
            )
            observations.append((radius_mm, candidate, shift_index == 0))
    clusters = []
    for radius_mm, candidate, is_base in sorted(
        observations, key=lambda item: item[0]
    ):
        cluster = next(
            (
                item for item in clusters
                if abs(item["mean_radius_mm"] - radius_mm) < 0.045
            ),
            None,
        )
        if cluster is None:
            cluster = {"observations": [], "mean_radius_mm": radius_mm}
            clusters.append(cluster)
        cluster["observations"].append((radius_mm, candidate, is_base))
        cluster["mean_radius_mm"] = float(np.mean(
            [item[0] for item in cluster["observations"]]
        ))
    stable = []
    for cluster in clusters:
        values = cluster["observations"]
        radii = [item[0] for item in values]
        detection_count = len(values)
        spread_mm = float(np.ptp(radii)) if len(radii) > 1 else 0.0
        if detection_count < 3 or spread_mm > 0.12:
            continue
        candidates = [item[1] for item in values]
        base_radii = [item[0] for item in values if item[2]]
        stable.append({
            "radius_mm": float(base_radii[0] if base_radii else np.median(radii)),
            "detection_count": detection_count,
            "detection_fraction": detection_count / len(shifts),
            "spread_mm": spread_mm,
            "median_score": float(np.median([item.score for item in candidates])),
            "minimum_scale_support": int(min(
                item.scale_support for item in candidates
            )),
            "uncertainty_mm": float(max(
                np.median([item.uncertainty_mm for item in candidates]),
                spread_mm * 0.5,
            )),
            "profile_width_mm": float(np.median([
                item.profile_width_mm for item in candidates
            ])),
            "sustained_contrast": float(np.median([
                item.sustained_contrast for item in candidates
            ])),
            "outside_uniformity": float(np.median([
                item.outside_uniformity for item in candidates
            ])),
            "inside_uniformity": float(np.median([
                item.inside_uniformity for item in candidates
            ])),
            "polarity_confidence": float(np.median([
                item.polarity_confidence for item in candidates
            ])),
        })
    stable.sort(key=lambda item: item["radius_mm"])
    return stable
