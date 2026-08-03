"""Conservative physical-scale cleanup for neural segmentation masks."""

from __future__ import annotations


def _outer_boundary(cv2, np, mask):
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
    eroded = cv2.erode(mask, kernel)
    return ((mask > 0) & (eroded == 0)).astype("uint8")


def _boundary_distances(cv2, np, source, target):
    source_boundary = _outer_boundary(cv2, np, source)
    target_boundary = _outer_boundary(cv2, np, target)
    if not np.any(source_boundary) or not np.any(target_boundary):
        return np.asarray([float("inf")])
    distance_to_source = cv2.distanceTransform(
        (source_boundary == 0).astype("uint8"), cv2.DIST_L2, 5
    )
    distance_to_target = cv2.distanceTransform(
        (target_boundary == 0).astype("uint8"), cv2.DIST_L2, 5
    )
    return np.concatenate(
        (distance_to_source[target_boundary > 0], distance_to_target[source_boundary > 0])
    )


def _complexity(cv2, mask, epsilon_px):
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    if not contours:
        return 10**9
    contour = max(contours, key=cv2.contourArea)
    return len(cv2.approxPolyDP(contour, epsilon_px, True))


def regularize_mask_boundary(
    cv2,
    np,
    mask,
    *,
    mm_per_pixel,
    maximum_movement_mm=0.35,
):
    """Remove small serrations only when measured displacement stays bounded."""
    maximum_radius_px = max(1, int(round(maximum_movement_mm / mm_per_pixel)))
    radii = sorted({1, max(1, maximum_radius_px // 2), maximum_radius_px})
    original_area = max(1, int(np.count_nonzero(mask)))
    original_components = cv2.connectedComponents((mask > 0).astype("uint8"))[0] - 1
    epsilon_px = max(1.0, 0.20 / mm_per_pixel)
    candidates = [("raw", mask.copy())]
    for radius in radii:
        size = radius * 2 + 1
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (size, size))
        closed = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)
        opened = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel)
        candidates.extend(
            (
                (f"close-r{radius}", closed),
                (f"open-r{radius}", opened),
                (
                    f"close-open-r{radius}",
                    cv2.morphologyEx(closed, cv2.MORPH_OPEN, kernel),
                ),
            )
        )

    reports = []
    accepted = []
    for name, candidate in candidates:
        distances = _boundary_distances(cv2, np, mask, candidate)
        p95_px = float(np.percentile(distances, 95))
        maximum_px = float(np.max(distances))
        area_change = abs(int(np.count_nonzero(candidate)) - original_area) / original_area
        complexity = _complexity(cv2, candidate, epsilon_px)
        component_count = (
            cv2.connectedComponents((candidate > 0).astype("uint8"))[0] - 1
        )
        valid = (
            name == "raw"
            or (
                p95_px * mm_per_pixel <= maximum_movement_mm
                and maximum_px * mm_per_pixel <= maximum_movement_mm * 1.75
                and area_change <= 0.015
                and component_count == original_components
            )
        )
        report = {
            "name": name,
            "accepted": valid,
            "complexity": complexity,
            "p95_movement_mm": p95_px * mm_per_pixel,
            "maximum_movement_mm": maximum_px * mm_per_pixel,
            "area_change_fraction": area_change,
            "component_count": component_count,
        }
        reports.append(report)
        if valid:
            accepted.append((complexity, p95_px, name, candidate, report))

    _complexity_score, _movement_score, _name, selected, selected_report = min(accepted)
    return selected, {
        "selected": selected_report,
        "maximum_allowed_movement_mm": maximum_movement_mm,
        "candidates": reports,
    }
