"""Compare real-scan segmentation strategies and render a zoomed uncertainty overlay."""

from __future__ import annotations

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import cv2
import numpy as np

from scan2sketch.core.backends import AnalysisSettings
from scan2sketch.core.calibration import Calibration
from scan2sketch.core.opencv_backend import OpenCVBackend
from scan2sketch.core.opencv_stability import analyze_grabcut_stability, analyze_stability


image_path = Path.home() / "Downloads" / "Scan_20260713 (2).png"
output_dir = ROOT / "build" / "opencv-real"
output_dir.mkdir(parents=True, exist_ok=True)
image = cv2.imread(str(image_path), cv2.IMREAD_COLOR)
backend = OpenCVBackend()
calibration = Calibration.from_dpi(300)
_component, selected, _candidates = backend._segment_saturated_object(
    image, AnalysisSettings(), calibration
)
stability = analyze_stability(
    cv2,
    np,
    image,
    selected["bbox_px"],
    selected["centroid_px"],
    selected["area_px"],
)
refined = analyze_grabcut_stability(cv2, np, stability)


def base_overlay(result):
    view = result.roi_bgr.copy()
    uncertain = result.uncertain_band > 0
    blend = view.copy()
    blend[uncertain] = (0, 165, 255)
    view = cv2.addWeighted(view, 0.72, blend, 0.28, 0)
    contours, _ = cv2.findContours(
        result.consensus_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE
    )
    cv2.drawContours(view, contours, -1, (0, 255, 0), 2, cv2.LINE_AA)
    return view


naive_overlay = base_overlay(stability)
overlay = base_overlay(refined)
center = tuple(round(value) for value in stability.center_roi_px)
cv2.circle(overlay, center, 3, (0, 0, 255), -1)

# Add the current mathematical proposals in crop coordinates for comparison.
analysis = backend.analyze(image_path, calibration, AnalysisSettings())
hexagon = analysis.diagnostics["hexagon_candidate"]
origin_x, origin_y = stability.roi_origin_px
hex_pixels = np.array(
    [
        [
            round(x_mm / calibration.mm_per_pixel - origin_x),
            round(image.shape[0] - 1 - y_mm / calibration.mm_per_pixel - origin_y),
        ]
        for x_mm, y_mm in hexagon["vertices_mm"]
    ],
    dtype="int32",
).reshape((-1, 1, 2))
cv2.polylines(overlay, [hex_pixels], True, (255, 255, 0), 2, cv2.LINE_AA)
circle = analysis.geometry.circles[0]
circle_center = (
    round(circle.center.x_mm / calibration.mm_per_pixel - origin_x),
    round(image.shape[0] - 1 - circle.center.y_mm / calibration.mm_per_pixel - origin_y),
)
cv2.circle(
    overlay,
    circle_center,
    round(circle.radius_mm / calibration.mm_per_pixel),
    (255, 0, 0),
    2,
    cv2.LINE_AA,
)
enlarged = cv2.resize(overlay, None, fx=4, fy=4, interpolation=cv2.INTER_NEAREST)
overlay_path = output_dir / "nut_segmentation_stability_zoom.png"
cv2.imwrite(str(overlay_path), enlarged)
comparison = np.hstack(
    (
        cv2.resize(naive_overlay, None, fx=3, fy=3, interpolation=cv2.INTER_NEAREST),
        cv2.resize(overlay, None, fx=3, fy=3, interpolation=cv2.INTER_NEAREST),
    )
)
cv2.putText(comparison, "NAIV: Schatten enthalten", (12, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (0, 0, 255), 2, cv2.LINE_AA)
cv2.putText(comparison, "VERFEINERT: stabiler Metallrand", (stability.roi_bgr.shape[1] * 3 + 12, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (0, 120, 0), 2, cv2.LINE_AA)
comparison_path = output_dir / "nut_segmentation_comparison.png"
cv2.imwrite(str(comparison_path), comparison)

mm_per_pixel = calibration.mm_per_pixel
family_counts = {}
for candidate in stability.candidates:
    family_counts[candidate.family] = family_counts.get(candidate.family, 0) + 1
report = {
    "image": str(image_path),
    "roi_origin_px": list(stability.roi_origin_px),
    "roi_size_px": [stability.roi_bgr.shape[1], stability.roi_bgr.shape[0]],
    "candidate_count": len(stability.candidates),
    "candidate_family_counts": family_counts,
    "candidate_areas_px": {
        candidate.name: candidate.area_px for candidate in stability.candidates
    },
    "radial_rms_range_px": stability.radial_rms_range_px,
    "radial_p95_range_px": stability.radial_p95_range_px,
    "radial_max_range_px": stability.radial_max_range_px,
    "radial_rms_range_mm": stability.radial_rms_range_px * mm_per_pixel,
    "radial_p95_range_mm": stability.radial_p95_range_px * mm_per_pixel,
    "radial_max_range_mm": stability.radial_max_range_px * mm_per_pixel,
    "uncertain_pixel_count": int(np.count_nonzero(stability.uncertain_band)),
    "consensus_area_px": int(np.count_nonzero(stability.consensus_mask)),
    "certain_area_px": int(np.count_nonzero(stability.certain_foreground)),
    "overlay": str(overlay_path),
    "comparison": str(comparison_path),
    "refined": {
        "candidate_count": len(refined.candidates),
        "candidate_areas_px": {
            candidate.name: candidate.area_px for candidate in refined.candidates
        },
        "radial_rms_range_mm": refined.radial_rms_range_px * mm_per_pixel,
        "radial_p95_range_mm": refined.radial_p95_range_px * mm_per_pixel,
        "radial_max_range_mm": refined.radial_max_range_px * mm_per_pixel,
        "uncertain_pixel_count": int(np.count_nonzero(refined.uncertain_band)),
        "consensus_area_px": int(np.count_nonzero(refined.consensus_mask)),
        "certain_area_px": int(np.count_nonzero(refined.certain_foreground)),
        "stable_for_review": (
            refined.radial_rms_range_px * mm_per_pixel <= 0.10
            and refined.radial_p95_range_px * mm_per_pixel <= 0.20
            and refined.radial_max_range_px * mm_per_pixel <= 0.30
        ),
    },
    "legend": {
        "green": "consensus outer contour",
        "orange": "pixels disputed by at least one strategy",
        "cyan": "regular hexagon candidate",
        "blue": "hole circle candidate",
        "red": "analysis centre",
    },
}
report_path = output_dir / "segmentation_stability.json"
report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
print(json.dumps(report, indent=2))
