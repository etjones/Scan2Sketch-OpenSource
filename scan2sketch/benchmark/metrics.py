"""Physical-unit metrics used to compare interchangeable vision backends."""

from __future__ import annotations

from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class MaskMetrics:
    intersection_over_union: float
    dice_score: float
    boundary_precision: float
    boundary_recall: float
    boundary_mean_mm: float
    boundary_rms_mm: float
    boundary_p95_mm: float
    boundary_max_mm: float
    hausdorff_mm: float
    area_error_percent: float
    perimeter_error_percent: float
    component_delta: int
    hole_delta: int

    def to_dict(self):
        return asdict(self)


def _binary(mask, np):
    result = np.asarray(mask) > 0
    if result.ndim != 2:
        raise ValueError("Benchmark masks must be two-dimensional.")
    return result.astype("uint8")


def _boundary(mask, cv2, np):
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3))
    return (mask != cv2.erode(mask, kernel)).astype("uint8")


def _topology(mask, cv2):
    components = cv2.connectedComponents(mask)[0] - 1
    contours, hierarchy = cv2.findContours(mask, cv2.RETR_TREE, cv2.CHAIN_APPROX_NONE)
    if hierarchy is None:
        return components, 0
    # Odd contour depth denotes a void; this also handles nested islands.
    holes = 0
    for index in range(len(contours)):
        depth = 0
        parent = int(hierarchy[0][index][3])
        while parent >= 0:
            depth += 1
            parent = int(hierarchy[0][parent][3])
        holes += depth % 2
    return components, holes


def compare_masks(reference, prediction, *, mm_per_pixel, cv2, np):
    """Compare masks with symmetric boundary distances in physical units."""
    if mm_per_pixel <= 0:
        raise ValueError("mm_per_pixel must be positive.")
    reference = _binary(reference, np)
    prediction = _binary(prediction, np)
    if reference.shape != prediction.shape:
        raise ValueError("Reference and prediction masks must have equal dimensions.")

    intersection = int(np.count_nonzero(reference & prediction))
    union = int(np.count_nonzero(reference | prediction))
    iou = intersection / union if union else 1.0
    reference_count = int(np.count_nonzero(reference))
    prediction_count = int(np.count_nonzero(prediction))
    dice = (
        2.0 * intersection / (reference_count + prediction_count)
        if reference_count + prediction_count
        else 1.0
    )

    reference_boundary = _boundary(reference, cv2, np)
    prediction_boundary = _boundary(prediction, cv2, np)
    predicted_distances = np.asarray([float("inf")], dtype="float64")
    reference_distances = np.asarray([float("inf")], dtype="float64")
    if not np.any(reference_boundary) or not np.any(prediction_boundary):
        distances_px = np.asarray([float("inf")], dtype="float64")
    else:
        to_reference = cv2.distanceTransform(1 - reference_boundary, cv2.DIST_L2, 5)
        to_prediction = cv2.distanceTransform(1 - prediction_boundary, cv2.DIST_L2, 5)
        predicted_distances = to_reference[prediction_boundary > 0].astype("float64")
        reference_distances = to_prediction[reference_boundary > 0].astype("float64")
        distances_px = np.concatenate((predicted_distances, reference_distances))
    if np.isfinite(distances_px).all():
        boundary_precision = float(np.mean(predicted_distances <= 1.0))
        boundary_recall = float(np.mean(reference_distances <= 1.0))
    else:
        boundary_precision = boundary_recall = 0.0
    distances_mm = distances_px * float(mm_per_pixel)

    reference_area = reference_count
    prediction_area = prediction_count
    area_error = (
        100.0 * abs(prediction_area - reference_area) / reference_area
        if reference_area
        else (0.0 if prediction_area == 0 else float("inf"))
    )
    reference_components, reference_holes = _topology(reference, cv2)
    prediction_components, prediction_holes = _topology(prediction, cv2)
    reference_contours, _ = cv2.findContours(reference, cv2.RETR_TREE, cv2.CHAIN_APPROX_NONE)
    prediction_contours, _ = cv2.findContours(prediction, cv2.RETR_TREE, cv2.CHAIN_APPROX_NONE)
    reference_perimeter = sum(cv2.arcLength(item, True) for item in reference_contours)
    prediction_perimeter = sum(cv2.arcLength(item, True) for item in prediction_contours)
    perimeter_error = (
        100.0 * abs(prediction_perimeter - reference_perimeter) / reference_perimeter
        if reference_perimeter
        else (0.0 if prediction_perimeter == 0 else float("inf"))
    )
    return MaskMetrics(
        intersection_over_union=float(iou),
        dice_score=float(dice),
        boundary_precision=boundary_precision,
        boundary_recall=boundary_recall,
        boundary_mean_mm=float(np.mean(distances_mm)),
        boundary_rms_mm=float(np.sqrt(np.mean(np.square(distances_mm)))),
        boundary_p95_mm=float(np.percentile(distances_mm, 95)),
        boundary_max_mm=float(np.max(distances_mm)),
        hausdorff_mm=float(np.max(distances_mm)),
        area_error_percent=float(area_error),
        perimeter_error_percent=float(perimeter_error),
        component_delta=prediction_components - reference_components,
        hole_delta=prediction_holes - reference_holes,
    )
