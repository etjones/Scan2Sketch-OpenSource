"""Snap a coarse foreground mask from a soft shadow to the first hard image edge."""

from __future__ import annotations

from dataclasses import dataclass
import math

from .opencv_stability import (
    MaskCandidate,
    StabilityResult,
    _boundary_disagreement,
    _radial_extent,
)


@dataclass(frozen=True)
class BoundaryRefinementDiagnostics:
    median_movement_px: float
    p95_movement_px: float
    maximum_movement_px: float
    moved_fraction: float


def _sample(mask, point):
    x, y = point
    x = int(round(x))
    y = int(round(y))
    if 0 <= y < mask.shape[0] and 0 <= x < mask.shape[1]:
        return int(mask[y, x])
    return 0


def snap_mask_to_first_edge(
    cv2,
    np,
    roi_bgr,
    mask,
    *,
    maximum_movement_px,
    gradient_threshold=30.0,
    mm_per_pixel=None,
):
    """Move each outer-boundary sample inward to the first strong edge.

    Scanner shadows form a broad, low-gradient halo around an object.  Searching
    only inward and accepting the *first* local gradient maximum prevents later
    texture, lettering and reflections inside the part from attracting the
    contour.
    """
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    if not contours:
        return mask.copy(), BoundaryRefinementDiagnostics(0.0, 0.0, 0.0, 0.0)
    contour = max(contours, key=cv2.contourArea)[:, 0, :].astype("float64")
    count = len(contour)
    if count < 16:
        return mask.copy(), BoundaryRefinementDiagnostics(0.0, 0.0, 0.0, 0.0)

    gray = cv2.cvtColor(roi_bgr, cv2.COLOR_BGR2GRAY)
    gray = cv2.GaussianBlur(gray, (7, 7), 0)
    gradient = cv2.magnitude(
        cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3),
        cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3),
    )
    tangent_span = max(8, min(16, count // 100))
    normals = []
    raw_movements = []
    # Never allow an automatic correction to search across a large fraction
    # of a small part. At 1200 dpi this is about one millimetre; larger shadow
    # ambiguities must remain visible for review instead of silently shrinking.
    maximum_movement_px = max(1, min(48, int(round(maximum_movement_px))))
    for index, point in enumerate(contour):
        tangent = (
            contour[(index + tangent_span) % count]
            - contour[(index - tangent_span) % count]
        )
        normal = np.array((-tangent[1], tangent[0]), dtype="float64")
        length = float(np.linalg.norm(normal))
        if length <= 1e-9:
            normal = np.array((0.0, 0.0))
        else:
            normal /= length
        if _sample(mask, point + normal * 5.0) < _sample(mask, point - normal * 5.0):
            normal = -normal
        normals.append(normal)

        samples = []
        for distance in range(maximum_movement_px + 1):
            x, y = np.rint(point + normal * distance).astype(int)
            samples.append(
                float(gradient[y, x])
                if 0 <= y < gradient.shape[0] and 0 <= x < gradient.shape[1]
                else 0.0
            )
        movement = 0
        for distance in range(2, len(samples) - 1):
            if (
                samples[distance] >= gradient_threshold
                and samples[distance] >= samples[distance - 1]
                and samples[distance] >= samples[distance + 1]
            ):
                movement = distance
                break
        raw_movements.append(movement)

    movements = np.asarray(raw_movements, dtype="float64")
    # A wide circular median removes isolated attraction to scratches or text.
    radius = max(8, min(25, count // 80))
    padded = np.concatenate((movements[-radius:], movements, movements[:radius]))
    movements = np.asarray(
        [np.median(padded[index : index + radius * 2 + 1]) for index in range(count)]
    )
    points = np.rint(contour + np.asarray(normals) * movements[:, None]).astype("int32")
    refined = np.zeros_like(mask)
    cv2.fillPoly(refined, [points], 255)
    return refined, BoundaryRefinementDiagnostics(
        median_movement_px=float(np.median(movements)),
        p95_movement_px=float(np.percentile(movements, 95)),
        maximum_movement_px=float(np.max(movements)),
        moved_fraction=float(np.count_nonzero(movements) / len(movements)),
    )


def refine_stability_to_edges(
    cv2, np, initial, *, maximum_movement_px, mm_per_pixel=None
):
    refined_candidates = []
    candidate_diagnostics = []
    # The bootstrap candidates deliberately span very different threshold
    # families.  Refining all of those preserves their unrelated gross errors.
    # Instead vary only the hard-edge acceptance threshold around the robust
    # bootstrap consensus.
    for gradient_threshold in (20.0, 25.0, 30.0, 35.0, 40.0):
        mask, diagnostics = snap_mask_to_first_edge(
            cv2,
            np,
            initial.roi_bgr,
            initial.consensus_mask,
            maximum_movement_px=maximum_movement_px,
            gradient_threshold=gradient_threshold,
            mm_per_pixel=mm_per_pixel,
        )
        area_px = int(np.count_nonzero(mask))
        if area_px > 0:
            refined_candidates.append(
                MaskCandidate(
                    name=f"Erste harte Kante G{gradient_threshold:.0f}",
                    family="edge-snapped",
                    mask=mask,
                    area_px=area_px,
                )
            )
        candidate_diagnostics.append(diagnostics)
    if not refined_candidates:
        return initial, candidate_diagnostics
    stack = np.stack([candidate.mask > 0 for candidate in refined_candidates], axis=0)
    votes = stack.sum(axis=0)
    consensus = (votes >= math.ceil(len(refined_candidates) / 2)).astype("uint8") * 255
    certain = (votes == len(refined_candidates)).astype("uint8") * 255
    uncertain = ((votes > 0) & (votes < len(refined_candidates))).astype("uint8") * 255
    extents = np.stack(
        [_radial_extent(np, candidate.mask, initial.center_roi_px) for candidate in refined_candidates],
        axis=0,
    )
    ranges = extents.max(axis=0) - extents.min(axis=0)
    rms, p95, maximum = _boundary_disagreement(cv2, np, refined_candidates)
    result = StabilityResult(
        roi_bgr=initial.roi_bgr,
        roi_origin_px=initial.roi_origin_px,
        candidates=refined_candidates,
        consensus_mask=consensus,
        certain_foreground=certain,
        uncertain_band=uncertain,
        center_roi_px=initial.center_roi_px,
        radial_rms_range_px=float(np.sqrt(np.mean(ranges**2))),
        radial_p95_range_px=float(np.percentile(ranges, 95)),
        radial_max_range_px=float(np.max(ranges)),
        per_angle_ranges_px=ranges,
        boundary_rms_disagreement_px=rms,
        boundary_p95_disagreement_px=p95,
        boundary_max_disagreement_px=maximum,
    )
    return result, candidate_diagnostics
