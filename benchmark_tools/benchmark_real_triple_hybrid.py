"""Run the current and experimental masks on representative real scans."""

from __future__ import annotations

import json
from pathlib import Path
import sys
import time

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scan2sketch.core.backends import AnalysisSettings
from scan2sketch.core.calibration import Calibration
from scan2sketch.core.contour_vectorization import vectorize_geometry_for_sketch
from scan2sketch.core.triple_hybrid_backend import TripleHybridBackend


CASES = [
    ("nut", Path.home() / "Downloads" / "Scan_20260713 (2).png", (95, 705), [(136, 705)]),
    ("washer", Path.home() / "Downloads" / "Scan_20260714 (2).png", (707, 820), [(707, 978)]),
    ("wrench", Path.home() / "Downloads" / "Scan_20260714 (4).png", (1060, 1600), []),
    ("box_open_upper", Path.home() / "Downloads" / "Scan_20260715 (2).png", (620, 450), []),
    ("box_closed_upper", Path.home() / "Downloads" / "Scan_20260715 (3).png", (1080, 970), []),
]


def mask_stats(mask, mm_per_pixel):
    binary = (mask > 0).astype("uint8")
    count, _, stats, _ = cv2.connectedComponentsWithStats(binary)
    contours, hierarchy = cv2.findContours(binary, cv2.RETR_TREE, cv2.CHAIN_APPROX_NONE)
    holes = 0 if hierarchy is None else sum(int(item[3] >= 0) for item in hierarchy[0])
    perimeter_px = sum(cv2.arcLength(item, True) for item in contours)
    area_px = int(np.count_nonzero(binary))
    return {
        "components": count - 1,
        "holes": holes,
        "area_mm2": area_px * mm_per_pixel ** 2,
        "perimeter_mm": perimeter_px * mm_per_pixel,
    }


def overlay(image, mask, colour):
    result = image.copy()
    contours, _ = cv2.findContours((mask > 0).astype("uint8"), cv2.RETR_TREE, cv2.CHAIN_APPROX_NONE)
    cv2.drawContours(result, contours, -1, colour, 5, cv2.LINE_AA)
    return result


def crop_comparison(image, current, triple, prompt, label):
    union = ((current > 0) | (triple > 0)).astype("uint8")
    points = cv2.findNonZero(union)
    if points is None:
        x, y, w, h = 0, 0, image.shape[1], image.shape[0]
    else:
        x, y, w, h = cv2.boundingRect(points)
        pad = max(50, int(0.08 * max(w, h)))
        x, y = max(0, x - pad), max(0, y - pad)
        w, h = min(image.shape[1] - x, w + 2 * pad), min(image.shape[0] - y, h + 2 * pad)
    left = overlay(image, current, (0, 0, 255))[y:y+h, x:x+w]
    right = overlay(image, triple, (0, 255, 0))[y:y+h, x:x+w]
    cv2.circle(left, (prompt[0] - x, prompt[1] - y), 10, (255, 220, 0), -1)
    cv2.circle(right, (prompt[0] - x, prompt[1] - y), 10, (255, 220, 0), -1)
    height = 900
    scale = height / max(left.shape[0], right.shape[0])
    size = (max(1, int(left.shape[1] * scale)), height)
    left, right = cv2.resize(left, size), cv2.resize(right, size)
    cv2.putText(left, "BISHERIGER HYBRID", (25, 55), cv2.FONT_HERSHEY_SIMPLEX, 1.4, (0, 0, 255), 4)
    cv2.putText(right, "DREIER-HYBRID", (25, 55), cv2.FONT_HERSHEY_SIMPLEX, 1.4, (0, 255, 0), 4)
    canvas = np.concatenate([left, right], axis=1)
    cv2.putText(canvas, label, (25, canvas.shape[0] - 25), cv2.FONT_HERSHEY_SIMPLEX, 1.1, (255, 200, 0), 3)
    return canvas


def main():
    output = ROOT / "build" / "benchmark-real-triple"
    output.mkdir(parents=True, exist_ok=True)
    backend = TripleHybridBackend(
        ROOT / "build" / "models" / "sam_vit_b_01ec64.pth",
        ROOT / "build" / "models" / "sam_hq_vit_tiny.pth",
    )
    calibration = Calibration.from_dpi(300.0)
    settings = AnalysisSettings(simplify_tolerance_mm=0.20)
    report = {"calibration_dpi": 300.0, "cases": []}
    overview = []
    for label, path, prompt, negative_points in CASES:
        image = cv2.imread(str(path), cv2.IMREAD_COLOR)
        if image is None:
            raise FileNotFoundError(path)
        started = time.perf_counter()
        try:
            result, fused, sources = backend.analyze_with_mask(
                path, calibration, settings, selection_point_px=prompt,
                negative_points_px=negative_points,
            )
        except Exception as exc:
            item = {
                "label": label, "source": str(path), "prompt_px": list(prompt),
                "error": f"{type(exc).__name__}: {exc}",
            }
            report["cases"].append(item)
            print(json.dumps(item), flush=True)
            continue
        elapsed = time.perf_counter() - started
        current = sources["sam-vit-b"]
        vector = vectorize_geometry_for_sketch(result.geometry)
        item = {
            "label": label, "source": str(path), "prompt_px": list(prompt),
            "negative_points_px": [list(point) for point in negative_points],
            "seconds": elapsed, "winner": result.diagnostics["fusion"]["winner"],
            "restored_holes": len(result.diagnostics["fusion"]["restored_holes"]),
            "background_matched_holes": len(result.diagnostics["fusion"]["background_matched_holes"]),
            "filled_spurious_holes": len(result.diagnostics["fusion"]["filled_spurious_holes"]),
            "current": mask_stats(current, calibration.mm_per_pixel),
            "triple": mask_stats(fused, calibration.mm_per_pixel),
            "validation_valid": result.diagnostics["validation"]["valid"],
            "validation_issues": result.diagnostics["validation"]["issues"],
            "sketch_segments": sum(len(loop.segments) for loop in vector.segment_loops),
            "sketch_circles": len(vector.circles),
        }
        report["cases"].append(item)
        comparison = crop_comparison(image, current, fused, prompt, label)
        cv2.imwrite(str(output / f"{label}_comparison.png"), comparison)
        overview.append(cv2.resize(comparison, (1200, 450)))
        cv2.imwrite(str(output / f"{label}_triple_mask.png"), fused)
        print(json.dumps(item), flush=True)
    if overview:
        cv2.imwrite(str(output / "real_scan_overview.png"), np.concatenate(overview, axis=0))
    (output / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
