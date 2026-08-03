"""Benchmark full 1200-dpi scans before and after scanner calibration."""

from __future__ import annotations

import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scan2sketch.core.backends import AnalysisSettings
from scan2sketch.core.calibration import Calibration
from scan2sketch.core.calibration_profile import (
    apply_profile_to_geometry,
    load_calibration_profile,
)
from scan2sketch.core.triple_hybrid_backend import TripleHybridBackend
from scan2sketch.core.validation import validate_scan_geometry


CASES = {
    "nut": {
        "image": ROOT / "build" / "real-1200-roi" / "nut.png",
        "selection": (360, 480),
        "holes": [(470, 482)],
        "origin_px": (24, 2340),
        "references_mm": {"outer": 7.8, "hole": 4.3},
    },
    "washer": {
        "image": ROOT / "build" / "real-1200-roi" / "washer.png",
        "selection": (520, 995),
        "holes": [(898, 994)],
        "origin_px": (1840, 2909),
        "references_mm": {"outer": 24.0, "hole": 13.2},
    },
    "square": {
        "image": ROOT / "build" / "real-1200-roi" / "square.png",
        "selection": (1423, 1218),
        "holes": [],
        "origin_px": (1857, 5902),
        "references_mm": {"sides": [25.7, 25.85]},
    },
    "wrench": {
        "image": ROOT / "build" / "real-1200-roi" / "wrench.png",
        "selection": (726, 3648),
        "holes": [],
        "origin_px": (3434, 3152),
        "references_mm": {},
    },
}


def oriented_dimensions(cv2, np, geometry):
    points = geometry.outer_loops[0].normalized_points()
    samples = np.asarray([[point.x_mm, point.y_mm] for point in points], dtype="float32")
    return sorted(float(value) for value in cv2.minAreaRect(samples)[1])


def candidates(geometry, kind):
    return [
        2.0 * float(item["circle"]["radius_mm"])
        for item in geometry.metadata.get("primitive_proposals", [])
        if item.get("kind") == kind and item.get("status") == "pending"
    ]


def main():
    output = ROOT / "build" / "calibrated-full-scan-benchmark"
    output.mkdir(parents=True, exist_ok=True)
    profile = load_calibration_profile()
    if profile is None:
        raise RuntimeError("The installed scanner calibration profile was not found.")
    backend = TripleHybridBackend(
        ROOT / "build" / "models" / "sam_vit_b_01ec64.pth",
        ROOT / "build" / "models" / "sam_hq_vit_tiny.pth",
    )
    calibration = Calibration.from_dpi(1200.0)
    settings = AnalysisSettings(simplify_tolerance_mm=0.05)
    report = {
        "profile_effective_dpi": profile["effective_dpi"],
        "profile_rms_mm": profile["distortion_rms_mm"],
        "cases": {},
    }
    for name, case in CASES.items():
        started = time.perf_counter()
        result, _mask, _sources = backend.analyze_with_mask(
            case["image"],
            calibration,
            settings,
            selection_point_px=case["selection"],
            negative_points_px=case["holes"],
        )
        before = result.geometry
        corrected = apply_profile_to_geometry(
            before,
            profile,
            image_height_px=_mask.shape[0],
            image_origin_px=case["origin_px"],
        )
        before_validation = validate_scan_geometry(before)
        corrected_validation = validate_scan_geometry(corrected)
        item = {
            "seconds": time.perf_counter() - started,
            "valid_before": before_validation.valid,
            "valid_corrected": corrected_validation.valid,
            "dimensions_before_mm": oriented_dimensions(
                backend.opencv.cv2, backend.opencv.np, before
            ),
            "dimensions_corrected_mm": oriented_dimensions(
                backend.opencv.cv2, backend.opencv.np, corrected
            ),
            "hole_candidates_before_mm": candidates(before, "hole_circle"),
            "hole_candidates_corrected_mm": candidates(corrected, "hole_circle"),
            "outer_candidates_before_mm": candidates(before, "outer_circle"),
            "outer_candidates_corrected_mm": candidates(corrected, "outer_circle"),
            "references_mm": case["references_mm"],
        }
        report["cases"][name] = item
        (output / f"{name}_corrected_geometry.json").write_text(
            corrected.to_json(), encoding="utf-8"
        )
        print(json.dumps({name: item}), flush=True)
    (output / "report.json").write_text(
        json.dumps(report, indent=2), encoding="utf-8"
    )
    print(output / "report.json")


if __name__ == "__main__":
    main()
