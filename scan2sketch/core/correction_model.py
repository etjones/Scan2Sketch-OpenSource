"""Turn segmentation disagreement into local, UI-ready correction sections."""

from __future__ import annotations

from dataclasses import dataclass
import math


@dataclass(frozen=True)
class CorrectionSection:
    start_index: int
    end_index: int
    point_count: int
    length_mm: float
    p95_disagreement_mm: float
    max_disagreement_mm: float
    bbox_mm: tuple[float, float, float, float]
    polyline_mm: tuple[tuple[float, float], ...]
    recommended_action: str = "Kontur lokal bestätigen"


def _circular_runs(marked):
    count = len(marked)
    if count == 0 or not any(marked):
        return []
    if all(marked):
        return [list(range(count))]
    start = next(index for index, value in enumerate(marked) if not value)
    runs = []
    current = []
    for offset in range(1, count + 1):
        index = (start + offset) % count
        if marked[index]:
            current.append(index)
        elif current:
            runs.append(current)
            current = []
    if current:
        runs.append(current)
    return runs


def _close_short_circular_gaps(marked, maximum_gap_points=8):
    result = list(bool(value) for value in marked)
    count = len(result)
    if count == 0 or not any(result):
        return result
    false_runs = _circular_runs([not value for value in result])
    for run in false_runs:
        if len(run) <= maximum_gap_points:
            for index in run:
                result[index] = True
    return result


def build_correction_sections(
    cv2,
    np,
    contour,
    candidates,
    roi_origin_px,
    image_height,
    mm_per_pixel,
    threshold_mm=0.25,
    minimum_length_mm=0.50,
):
    """Locate contour runs whose position disagrees across candidate masks."""
    if len(contour) == 0 or len(candidates) < 2:
        return [], []
    points = contour[:, 0, :].astype(int)
    local_x = points[:, 0] - int(roi_origin_px[0])
    local_y = points[:, 1] - int(roi_origin_px[1])
    maps = []
    for candidate in candidates:
        contours, _ = cv2.findContours(
            candidate.mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE
        )
        if not contours:
            continue
        boundary = np.zeros_like(candidate.mask)
        cv2.drawContours(boundary, [max(contours, key=cv2.contourArea)], -1, 255, 1)
        maps.append(cv2.distanceTransform(255 - boundary, cv2.DIST_L2, 3))
    if len(maps) < 2:
        return [], []
    valid = (
        (local_x >= 0)
        & (local_y >= 0)
        & (local_x < maps[0].shape[1])
        & (local_y < maps[0].shape[0])
    )
    disagreement_px = np.zeros(len(points), dtype=float)
    for distance_map in maps:
        sampled = np.zeros(len(points), dtype=float)
        sampled[valid] = distance_map[local_y[valid], local_x[valid]]
        disagreement_px = np.maximum(disagreement_px, sampled)
    disagreement_mm = disagreement_px * mm_per_pixel
    marked = _close_short_circular_gaps(disagreement_mm > threshold_mm)
    runs = _circular_runs(marked)
    sections = []
    for run in runs:
        length_mm = 0.0
        for first, second in zip(run, run[1:]):
            length_mm += math.hypot(
                float(points[second, 0] - points[first, 0]),
                float(points[second, 1] - points[first, 1]),
            ) * mm_per_pixel
        if length_mm < minimum_length_mm:
            continue
        polyline = tuple(
            (
                float(points[index, 0] * mm_per_pixel),
                float((image_height - 1 - points[index, 1]) * mm_per_pixel),
            )
            for index in run
        )
        xs = [value[0] for value in polyline]
        ys = [value[1] for value in polyline]
        values = disagreement_mm[run]
        sections.append(
            CorrectionSection(
                run[0],
                run[-1],
                len(run),
                length_mm,
                float(np.percentile(values, 95)),
                float(np.max(values)),
                (min(xs), min(ys), max(xs), max(ys)),
                polyline,
            )
        )
    return sections, disagreement_mm.tolist()
