"""Deterministic quality scoring for several independent segmentation masks."""

from __future__ import annotations

import math


def _component_at_seed(cv2, np, mask, seed):
    mask = (mask > 0).astype("uint8")
    count, labels, stats, _ = cv2.connectedComponentsWithStats(mask)
    if count <= 1:
        return mask * 255
    label = 0
    if seed is not None:
        x, y = int(round(seed[0])), int(round(seed[1]))
        if 0 <= y < labels.shape[0] and 0 <= x < labels.shape[1]:
            label = int(labels[y, x])
    if label <= 0:
        label = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    return (labels == label).astype("uint8") * 255


def _iou(np, first, second):
    first, second = first > 0, second > 0
    union = int(np.count_nonzero(first | second))
    return float(np.count_nonzero(first & second) / union) if union else 1.0


def _score(cv2, np, image_bgr, mask, sources, expected_area_px):
    foreground = mask > 0
    area = int(np.count_nonzero(foreground))
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3))
    boundary = (mask != cv2.erode(mask, kernel))
    gray = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2GRAY)
    gray = cv2.GaussianBlur(gray, (5, 5), 0)
    gradient = cv2.magnitude(
        cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3),
        cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3),
    )
    scale = max(1.0, float(np.percentile(gradient, 99)))
    edge_values = gradient[boundary]
    edge_alignment = float(np.median(edge_values) / scale) if len(edge_values) else 0.0
    agreement = float(np.mean([_iou(np, mask, source) for source in sources]))
    contours, hierarchy = cv2.findContours(mask, cv2.RETR_TREE, cv2.CHAIN_APPROX_NONE)
    perimeter = sum(float(cv2.arcLength(contour, True)) for contour in contours)
    complexity = perimeter / max(1.0, math.sqrt(area))
    holes = 0
    if hierarchy is not None:
        holes = sum(int(item[3] >= 0) for item in hierarchy[0])
    area_penalty = abs(math.log(max(1.0, area) / max(1.0, expected_area_px)))
    # Strong image-edge support wins; agreement prevents one unstable model from
    # dominating. Area and excessive perimeter are only conservative tie-breakers.
    total = 3.0 * edge_alignment + 0.8 * agreement - 0.25 * area_penalty
    total -= 0.012 * max(0.0, complexity - 12.0)
    total -= 0.015 * max(0, holes - 8)
    return {
        "score": total, "edge_alignment": edge_alignment, "agreement": agreement,
        "area_px": area, "area_penalty": area_penalty, "complexity": complexity,
        "hole_count": holes,
    }


def restore_enclosed_holes(cv2, np, target_mask, source_mask, *, min_area_px=9.0):
    """Copy genuine enclosed background regions without moving the outer edge.

    The threshold backend is often much better at retaining holes than prompt
    segmenters.  Only closed child contours whose centre is still inside the
    fused silhouette are transferred; exterior background and detached noise
    therefore cannot alter the selected object.
    """
    target = (target_mask > 0).astype("uint8") * 255
    source = (source_mask > 0).astype("uint8") * 255
    contours, hierarchy = cv2.findContours(source, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
    restored = []
    if hierarchy is None:
        return target, restored
    for index, contour in enumerate(contours):
        if hierarchy[0][index][3] < 0:
            continue
        area = float(abs(cv2.contourArea(contour)))
        if area < float(min_area_px):
            continue
        moments = cv2.moments(contour)
        if abs(moments["m00"]) < 1e-9:
            continue
        cx = int(round(moments["m10"] / moments["m00"]))
        cy = int(round(moments["m01"] / moments["m00"]))
        if not (0 <= cy < target.shape[0] and 0 <= cx < target.shape[1]):
            continue
        if target[cy, cx] == 0:
            continue
        cv2.drawContours(target, [contour], -1, 0, thickness=cv2.FILLED)
        restored.append({"area_px": area, "centroid_px": [cx, cy]})
    return target, restored


def restore_background_matched_holes(
    cv2, np, image_bgr, target_mask, *, min_area_px=9.0, ring_radius_px=10,
    min_core_radius_px=2.0,
):
    """Recover openings that visually expose the surrounding scanner bed.

    This complements model masks on washers and slots: a real through-hole has
    approximately the same Lab colour as the nearby exterior background.  The
    operation can only subtract regions safely inside the existing outer loop.
    """
    target = (target_mask > 0).astype("uint8") * 255
    foreground = target > 0
    external, _ = cv2.findContours(target, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    solid = np.zeros_like(target)
    cv2.drawContours(solid, external, -1, 255, thickness=cv2.FILLED)
    radius = max(2, int(round(ring_radius_px)))
    kernel_size = 2 * radius + 1
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (kernel_size, kernel_size))
    ring = (cv2.dilate(foreground.astype("uint8"), kernel) > 0) & ~foreground
    if not np.any(ring):
        return target, []
    lab = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2LAB).astype("float32")
    background = np.median(lab[ring], axis=0)
    distance = np.linalg.norm(lab - background, axis=2)
    # A capped Lab tolerance is intentional: metal highlights and white
    # lettering may be bright, but are not actually the scanner background.
    tolerance = min(25.0, max(8.0, float(np.percentile(distance[ring], 75))))
    candidate = (foreground & (distance <= tolerance)).astype("uint8")
    candidate = cv2.morphologyEx(
        candidate, cv2.MORPH_OPEN,
        cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5)),
    )
    count, labels, stats, _ = cv2.connectedComponentsWithStats(candidate)
    safe_interior = cv2.erode(
        (solid > 0).astype("uint8"),
        cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5)),
    ) > 0
    max_area = 0.45 * float(np.count_nonzero(solid))
    restored = []
    for label in range(1, count):
        area = float(stats[label, cv2.CC_STAT_AREA])
        component = labels == label
        if area < float(min_area_px) or area > max_area:
            continue
        if np.any(component & ~safe_interior):
            continue
        core_radius = float(cv2.distanceTransform(component.astype("uint8"), cv2.DIST_L2, 5).max())
        if core_radius < float(min_core_radius_px):
            continue
        target[component] = 0
        restored.append({"area_px": area, "core_radius_px": core_radius})
    # Subtracting a background-matched opening can expose isolated foreground
    # speckles that used to sit inside a falsely filled hole. Keep only the
    # actual object's largest connected component.
    target = _component_at_seed(cv2, np, target, None)
    return target, restored


def fill_spurious_holes(cv2, np, mask, *, min_area_px, min_core_radius_px):
    """Fill tiny or engraving-like enclosed gaps while retaining real holes."""
    result = (mask > 0).astype("uint8") * 255
    contours, hierarchy = cv2.findContours(result, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
    filled = []
    if hierarchy is None:
        return result, filled
    for index, contour in enumerate(contours):
        if hierarchy[0][index][3] < 0:
            continue
        area = float(abs(cv2.contourArea(contour)))
        hole = np.zeros_like(result)
        cv2.drawContours(hole, [contour], -1, 255, thickness=cv2.FILLED)
        core = float(cv2.distanceTransform((hole > 0).astype("uint8"), cv2.DIST_L2, 5).max())
        if area >= float(min_area_px) and core >= float(min_core_radius_px):
            continue
        cv2.drawContours(result, [contour], -1, 255, thickness=cv2.FILLED)
        filled.append({"area_px": area, "core_radius_px": core})
    return result, filled


def fuse_masks(cv2, np, image_bgr, masks, *, seed_px=None, expected_area_px=None):
    """Return the best source/union/intersection/majority candidate and report."""
    if len(masks) < 2:
        raise ValueError("At least two masks are required for fusion.")
    normalized = {
        name: _component_at_seed(cv2, np, mask, seed_px)
        for name, mask in masks.items()
    }
    stack = np.stack([mask > 0 for mask in normalized.values()], axis=0)
    candidates = dict(normalized)
    candidates["majority"] = (np.sum(stack, axis=0) >= math.ceil(len(normalized) / 2)).astype("uint8") * 255
    candidates["union"] = np.any(stack, axis=0).astype("uint8") * 255
    candidates["intersection"] = np.all(stack, axis=0).astype("uint8") * 255
    candidates = {
        name: _component_at_seed(cv2, np, mask, seed_px)
        for name, mask in candidates.items()
        if np.any(mask)
    }
    source_masks = list(normalized.values())
    expected_area_px = expected_area_px or float(np.median([np.count_nonzero(item) for item in source_masks]))
    details = {
        name: _score(cv2, np, image_bgr, mask, source_masks, expected_area_px)
        for name, mask in candidates.items()
    }
    winner = max(details, key=lambda name: details[name]["score"])
    # OpenCV is particularly valuable when both learned segmenters erase small
    # holes.  On a plain silhouette, however, scanner shadows can give its
    # threshold edge a deceptively strong gradient score.  In that case use the
    # three-way pixel consensus instead of letting one deterministic mask move
    # an otherwise agreed boundary.
    if winner == "opencv" and "majority" in candidates:
        learned_holes = max(
            (item["hole_count"] for name, item in details.items()
             if name not in {"opencv", "majority", "union", "intersection"}),
            default=0,
        )
        if details["opencv"]["hole_count"] <= learned_holes:
            winner = "majority"
    return candidates[winner], {"winner": winner, "candidates": details}
