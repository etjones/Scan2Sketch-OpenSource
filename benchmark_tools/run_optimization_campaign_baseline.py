"""Three-repeat real 1200-dpi baseline for the five-pass campaign."""

from __future__ import annotations

import json
import argparse
from pathlib import Path
import statistics
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scan2sketch.core.backends import AnalysisSettings
from scan2sketch.core.calibration import Calibration
from scan2sketch.core.segment_hybrid import build_segment_hybrid_plan
from scan2sketch.core.triple_hybrid_backend import TripleHybridBackend


CASES = {
    "nut": {
        "prompt": (360, 480), "holes": [(470, 482)],
        "outer_reference_mm": 7.80, "hole_reference_mm": 4.30,
    },
    "washer": {
        "prompt": (520, 995), "holes": [(898, 994)],
        "outer_reference_mm": 24.00, "hole_reference_mm": 13.20,
    },
    "square": {
        "prompt": (1423, 1218), "holes": [],
        "outer_reference_mm": [25.70, 25.85],
    },
    "wrench": {
        "prompt": (726, 3648), "holes": [],
    },
}


def oriented_dimensions(cv2, mask, scale):
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    dimensions = cv2.minAreaRect(max(contours, key=cv2.contourArea))[1]
    return sorted(float(value) * scale for value in dimensions)


def candidate_diameters(geometry, kind):
    return [
        2.0 * float(item["circle"]["radius_mm"])
        for item in geometry.metadata.get("primitive_proposals", [])
        if item.get("kind") == kind and item.get("status") == "pending"
    ]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--cases", nargs="*", choices=sorted(CASES))
    parser.add_argument("--output-name", default="baseline")
    parser.add_argument("--repeats", type=int, default=3)
    args = parser.parse_args()
    output = ROOT / "build" / "optimization-campaign"
    output.mkdir(parents=True, exist_ok=True)
    backend = TripleHybridBackend(
        ROOT / "build" / "models" / "sam_vit_b_01ec64.pth",
        ROOT / "build" / "models" / "sam_hq_vit_tiny.pth",
    )
    calibration = Calibration.from_dpi(1200.0)
    settings = AnalysisSettings(simplify_tolerance_mm=0.05)
    report = {
        "repeats": args.repeats,
        "dpi": 1200.0,
        "device": backend.sam.device,
        "cases": {},
    }
    selected_cases = args.cases or list(CASES)
    for name in selected_cases:
        config = CASES[name]
        repeats = []
        for repeat in range(args.repeats):
            started = time.perf_counter()
            result, mask, _sources = backend.analyze_with_mask(
                ROOT / "build" / "real-1200-roi" / f"{name}.png",
                calibration,
                settings,
                selection_point_px=config["prompt"],
                negative_points_px=config["holes"],
            )
            item = {
                "repeat": repeat + 1,
                "seconds": time.perf_counter() - started,
                "oriented_dimensions_mm": oriented_dimensions(
                    backend.opencv.cv2, mask, calibration.mm_per_pixel
                ),
                "hole_candidates_mm": candidate_diameters(
                    result.geometry, "hole_circle"
                ),
                "outer_circle_candidates_mm": candidate_diameters(
                    result.geometry, "outer_circle"
                ),
                "valid": result.diagnostics["validation"]["valid"],
            }
            if "hole_reference_mm" in config and item["hole_candidates_mm"]:
                reference = config["hole_reference_mm"]
                item["best_hole_error_mm"] = min(
                    abs(value - reference)
                    for value in item["hole_candidates_mm"]
                )
            if name == "wrench" and result.geometry.outer_loops:
                plan = build_segment_hybrid_plan(result.geometry.outer_loops[0])
                item["hybrid_sections"] = len(plan["sections"])
                item["hybrid_candidates"] = sum(
                    len(section["candidates"]) for section in plan["sections"]
                )
                item["hybrid_line_sections"] = sum(
                    any(candidate["kind"] == "line" for candidate in section["candidates"])
                    for section in plan["sections"]
                )
            repeats.append(item)
            print(json.dumps({name: item}), flush=True)
        report["cases"][name] = {
            "repeats": repeats,
            "median_seconds": statistics.median(
                item["seconds"] for item in repeats
            ),
            "maximum_runtime_spread_seconds": max(
                item["seconds"] for item in repeats
            ) - min(item["seconds"] for item in repeats),
        }
    output_name = (
        args.output_name
        if args.output_name.lower().endswith(".json")
        else f"{args.output_name}.json"
    )
    target = output / output_name
    target.write_text(
        json.dumps(report, indent=2), encoding="utf-8"
    )
    print(target)


if __name__ == "__main__":
    main()
