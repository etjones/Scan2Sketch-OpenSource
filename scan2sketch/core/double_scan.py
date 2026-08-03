"""Optional 180-degree double-scan registration and edge agreement."""

from __future__ import annotations

from dataclasses import dataclass

from .image_metadata import read_image_scale, read_image_size


@dataclass(frozen=True)
class DoubleScanResult:
    aligned_secondary_mask: object
    stable_mask: object
    possible_mask: object
    translation_px: tuple[float, float]
    disagreement_fraction: float
    boundary_p95_disagreement_mm: float
    accepted: bool
    reason: str


def validate_double_scan_files(primary_path, secondary_path):
    primary_size = read_image_size(primary_path)
    secondary_size = read_image_size(secondary_path)
    if primary_size is None or secondary_size is None:
        return False, "image-metadata-unreadable"
    if primary_size != secondary_size:
        return False, "pixel-size-mismatch"
    primary_scale = read_image_scale(primary_path)
    secondary_scale = read_image_scale(secondary_path)
    if (
        primary_scale.suggested_dpi is not None
        and secondary_scale.suggested_dpi is not None
        and abs(primary_scale.suggested_dpi - secondary_scale.suggested_dpi)
        / max(primary_scale.suggested_dpi, secondary_scale.suggested_dpi)
        > 0.001
    ):
        return False, "dpi-mismatch"
    return True, "accepted"


def compare_rotated_scans(
    cv2,
    np,
    primary_mask,
    secondary_mask,
    *,
    mm_per_pixel,
    maximum_translation_mm=5.0,
    maximum_disagreement_fraction=0.12,
):
    if primary_mask.shape != secondary_mask.shape:
        raise ValueError("Beide Scans müssen dieselbe Pixelgröße besitzen.")
    rotated = cv2.rotate(secondary_mask, cv2.ROTATE_180)
    primary_float = (primary_mask > 0).astype("float32")
    rotated_float = (rotated > 0).astype("float32")
    shift, response = cv2.phaseCorrelate(primary_float, rotated_float)
    maximum_translation_px = maximum_translation_mm / mm_per_pixel
    if max(abs(shift[0]), abs(shift[1])) > maximum_translation_px:
        empty = np.zeros_like(primary_mask)
        return DoubleScanResult(
            empty, empty, empty, tuple(map(float, shift)), 1.0, float("inf"),
            False, "translation-too-large",
        )
    transform = np.asarray(
        [[1.0, 0.0, -shift[0]], [0.0, 1.0, -shift[1]]], dtype="float32"
    )
    aligned = cv2.warpAffine(
        rotated,
        transform,
        (primary_mask.shape[1], primary_mask.shape[0]),
        flags=cv2.INTER_NEAREST,
        borderMode=cv2.BORDER_CONSTANT,
        borderValue=0,
    )
    primary_binary = primary_mask > 0
    secondary_binary = aligned > 0
    stable = (primary_binary & secondary_binary).astype("uint8") * 255
    possible = (primary_binary | secondary_binary).astype("uint8") * 255
    union_count = int(np.count_nonzero(possible))
    disagreement = int(np.count_nonzero(primary_binary ^ secondary_binary))
    disagreement_fraction = disagreement / max(union_count, 1)

    primary_edge = cv2.morphologyEx(
        primary_binary.astype("uint8"), cv2.MORPH_GRADIENT,
        cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3)),
    )
    secondary_edge = cv2.morphologyEx(
        secondary_binary.astype("uint8"), cv2.MORPH_GRADIENT,
        cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3)),
    )
    distance = cv2.distanceTransform(1 - secondary_edge, cv2.DIST_L2, 5)
    edge_distances = distance[primary_edge > 0] * mm_per_pixel
    p95 = float(np.percentile(edge_distances, 95)) if edge_distances.size else 0.0
    accepted = (
        response > 0.05
        and disagreement_fraction <= maximum_disagreement_fraction
    )
    return DoubleScanResult(
        aligned,
        stable,
        possible,
        tuple(map(float, shift)),
        float(disagreement_fraction),
        p95,
        accepted,
        "accepted" if accepted else "scan-disagreement",
    )
