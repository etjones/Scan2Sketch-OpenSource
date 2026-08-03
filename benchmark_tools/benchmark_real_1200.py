"""Measure the production triple hybrid on the user's 1200 dpi scans."""

from __future__ import annotations

import json
import argparse
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scan2sketch.core.backends import AnalysisSettings
from scan2sketch.core.calibration import Calibration
from scan2sketch.core.triple_hybrid_backend import TripleHybridBackend


CASES = {
    "nut": {"prompt": (360, 480), "holes": [(470, 482)], "expected": [7.8, 4.3]},
    "washer": {"prompt": (520, 995), "holes": [(898, 994)], "expected": [24.0, 13.2]},
    "square": {"prompt": (1423, 1218), "holes": [], "expected": [25.7, 25.85]},
    "wrench": {"prompt": (726, 3648), "holes": [], "expected": []},
}


def bounds_mm(geometry):
    points = [point for loop in geometry.outer_loops for point in loop.normalized_points()]
    if not points:
        return None
    xs = [point.x_mm for point in points]
    ys = [point.y_mm for point in points]
    return [max(xs) - min(xs), max(ys) - min(ys)]


def oriented_dimensions_mm(cv2, mask, mm_per_pixel):
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    if not contours:
        return None
    dimensions = cv2.minAreaRect(max(contours, key=cv2.contourArea))[1]
    return sorted(float(value) * mm_per_pixel for value in dimensions)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--cases", nargs="*", choices=sorted(CASES))
    args = parser.parse_args()
    output = ROOT / "build" / "real-1200-baseline"
    output.mkdir(parents=True, exist_ok=True)
    backend = TripleHybridBackend(
        ROOT / "build" / "models" / "sam_vit_b_01ec64.pth",
        ROOT / "build" / "models" / "sam_hq_vit_tiny.pth",
    )
    calibration = Calibration.from_dpi(1200.0)
    settings = AnalysisSettings(simplify_tolerance_mm=0.05)
    report = {"dpi": 1200.0, "mm_per_pixel": calibration.mm_per_pixel, "cases": {}}
    selected_cases = args.cases or list(CASES)
    for label in selected_cases:
        config = CASES[label]
        path = ROOT / "build" / "real-1200-roi" / f"{label}.png"
        started = time.perf_counter()
        result, mask, sources = backend.analyze_with_mask(
            path,
            calibration,
            settings,
            selection_point_px=config["prompt"],
            negative_points_px=config["holes"],
        )
        proposals = result.geometry.metadata.get("primitive_proposals", [])
        outer_circle = next(
            (2.0 * float(item["circle"]["radius_mm"])
             for item in proposals if item.get("kind") == "outer_circle"),
            None,
        )
        holes = [2.0 * circle.radius_mm for circle in result.geometry.circles if circle.is_hole]
        item = {
            "seconds": time.perf_counter() - started,
            "expected_mm": config["expected"],
            "bounds_mm": bounds_mm(result.geometry),
            "oriented_dimensions_mm": oriented_dimensions_mm(
                backend.opencv.cv2, mask, calibration.mm_per_pixel
            ),
            "outer_circle_diameter_mm": outer_circle,
            "hole_diameters_mm": holes,
            "outer_loops": len(result.geometry.outer_loops),
            "inner_loops": len(result.geometry.inner_loops),
            "circles": len(result.geometry.circles),
            "fusion_winner": result.diagnostics["fusion"]["winner"],
            "valid": result.diagnostics["validation"]["valid"],
            "issues": result.diagnostics["validation"]["issues"],
        }
        report["cases"][label] = item
        (output / f"{label}_geometry.json").write_text(
            result.geometry.to_json(), encoding="utf-8"
        )
        backend.opencv.cv2.imwrite(str(output / f"{label}_mask.png"), mask)
        print(json.dumps({label: item}), flush=True)
    (output / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
