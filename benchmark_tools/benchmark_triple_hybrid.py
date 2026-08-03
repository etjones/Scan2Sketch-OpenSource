"""Compare the current hybrid mask with experimental three-way fusion."""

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

from scan2sketch.benchmark.metrics import compare_masks
from scan2sketch.core.backends import AnalysisSettings
from scan2sketch.core.calibration import Calibration
from scan2sketch.core.contour_vectorization import vectorize_geometry_for_sketch
from scan2sketch.core.triple_hybrid_backend import TripleHybridBackend


def prompt_from_mask(mask):
    distance = cv2.distanceTransform((mask > 0).astype("uint8"), cv2.DIST_L2, 5)
    return list(map(float, cv2.minMaxLoc(distance)[3]))


def geometry_counts(geometry):
    vector = vectorize_geometry_for_sketch(geometry)
    return {
        "outer_loops": len(vector.outer_loops), "inner_loops": len(vector.inner_loops),
        "circles": len(vector.circles),
        "segments": sum(len(loop.segments) for loop in vector.segment_loops),
    }


def main():
    dataset = ROOT / "build" / "benchmark-pilot"
    output = ROOT / "build" / "benchmark-triple-hybrid"
    output.mkdir(parents=True, exist_ok=True)
    backend = TripleHybridBackend(
        ROOT / "build" / "models" / "sam_vit_b_01ec64.pth",
        ROOT / "build" / "models" / "sam_hq_vit_tiny.pth",
    )
    settings = AnalysisSettings(simplify_tolerance_mm=0.20)
    calibration = Calibration.from_dpi(300.0)
    report = {"schema_version": "1.0", "cases": []}
    for part_dir in sorted((dataset / "parts").glob("part_*")):
        view = part_dir / "views" / "view_000"
        image_path = view / "scanner_shadow.png"
        reference = cv2.imread(str(view / "ideal_binary_mask.png"), cv2.IMREAD_GRAYSCALE)
        prompt = prompt_from_mask(reference)
        started = time.perf_counter()
        result, fused, sources = backend.analyze_with_mask(
            image_path, calibration, settings, selection_point_px=prompt
        )
        seconds = time.perf_counter() - started
        case = {
            "part_id": part_dir.name, "seconds": seconds,
            "winner": result.diagnostics["fusion"]["winner"],
            "validation_valid": result.diagnostics["validation"]["valid"],
            "geometry": geometry_counts(result.geometry), "masks": {},
        }
        masks = {"current-hybrid": sources["sam-vit-b"], "triple-hybrid": fused}
        case_dir = output / part_dir.name
        case_dir.mkdir(exist_ok=True)
        for name, mask in masks.items():
            cv2.imwrite(str(case_dir / f"{name}.png"), mask)
            case["masks"][name] = compare_masks(
                reference, mask, mm_per_pixel=calibration.mm_per_pixel, cv2=cv2, np=np
            ).to_dict()
        report["cases"].append(case)
        print(json.dumps(case), flush=True)
    for name in ("current-hybrid", "triple-hybrid"):
        values = [case["masks"][name] for case in report["cases"]]
        report.setdefault("summary", {})[name] = {
            "mean_iou": float(np.mean([item["intersection_over_union"] for item in values])),
            "mean_boundary_p95_mm": float(np.mean([item["boundary_p95_mm"] for item in values])),
            "topology_failures": sum(
                item["component_delta"] != 0 or item["hole_delta"] != 0 for item in values
            ),
        }
    report["summary"]["triple-hybrid"]["mean_seconds"] = float(
        np.mean([case["seconds"] for case in report["cases"]])
    )
    (output / "summary.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report["summary"], indent=2))


if __name__ == "__main__":
    main()
