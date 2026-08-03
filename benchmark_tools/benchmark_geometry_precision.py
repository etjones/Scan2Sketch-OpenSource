"""Deterministic CAD-stage benchmark against pilot ground-truth masks."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scan2sketch.benchmark.metrics import compare_masks
from scan2sketch.core.backends import AnalysisSettings
from scan2sketch.core.calibration import Calibration
from scan2sketch.core.opencv_backend import OpenCVBackend


def rasterize(geometry, shape):
    height, width = shape
    result = np.zeros(shape, dtype="uint8")
    scale = geometry.mm_per_pixel
    def pixels(loop):
        return np.asarray([
            [round(point.x_mm / scale), round(height - 1 - point.y_mm / scale)]
            for point in loop.points
        ], dtype="int32")
    for loop in geometry.outer_loops:
        cv2.fillPoly(result, [pixels(loop)], 255)
    for loop in geometry.inner_loops:
        cv2.fillPoly(result, [pixels(loop)], 0)
    for circle in geometry.circles:
        center = (
            round(circle.center.x_mm / scale),
            round(height - 1 - circle.center.y_mm / scale),
        )
        cv2.circle(result, center, round(circle.radius_mm / scale), 0 if circle.is_hole else 255, -1)
    return result


def run_once(dataset, simplify_mm, precision_mm=0.06, dpi_filter=None):
    backend = OpenCVBackend()
    cases = []
    for part in sorted((dataset / "parts").glob("part_*")):
        for view in sorted((part / "views").glob("view_*")):
            reference = cv2.imread(str(view / "ideal_binary_mask.png"), cv2.IMREAD_GRAYSCALE)
            metadata = json.loads((view / "render_metadata.json").read_text(encoding="utf-8"))
            if dpi_filter is not None and abs(float(metadata["dpi"]) - dpi_filter) > 0.01:
                continue
            mm_per_pixel = float(metadata["mm_per_pixel"])
            outer, inner, diagnostics = backend.extract_mask_loops(
                reference,
                Calibration(mm_per_pixel, "benchmark-ground-truth"),
                AnalysisSettings(
                    simplify_tolerance_mm=simplify_mm,
                    precision_simplify_tolerance_mm=precision_mm,
                ),
            )
            from scan2sketch.core.models import ScanGeometry
            geometry = ScanGeometry(mm_per_pixel, outer, inner)
            predicted = rasterize(geometry, reference.shape)
            metrics = compare_masks(
                reference, predicted, mm_per_pixel=mm_per_pixel, cv2=cv2, np=np
            ).to_dict()
            cases.append({
                "part_id": part.name,
                "view": view.name,
                "metrics": metrics,
                "outer_points": sum(len(loop.points) for loop in outer),
                "inner_points": sum(len(loop.points) for loop in inner),
                "diagnostics": diagnostics,
            })
    keys = ("intersection_over_union", "boundary_mean_mm", "boundary_rms_mm",
            "boundary_p95_mm", "boundary_max_mm", "area_error_percent")
    summary = {key: float(np.mean([case["metrics"][key] for case in cases])) for key in keys}
    summary["mean_points"] = float(np.mean([
        case["outer_points"] + case["inner_points"] for case in cases
    ]))
    summary["topology_failures"] = sum(
        case["metrics"]["component_delta"] != 0 or case["metrics"]["hole_delta"] != 0
        for case in cases
    )
    canonical = json.dumps({"summary": summary, "cases": cases}, sort_keys=True)
    return {"summary": summary, "cases": cases, "sha256": hashlib.sha256(canonical.encode()).hexdigest()}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", type=Path, default=ROOT / "build" / "benchmark-pilot")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--simplify-mm", type=float, default=0.20)
    parser.add_argument("--precision-mm", type=float, default=0.06)
    parser.add_argument("--dpi", type=float)
    args = parser.parse_args()
    runs = [
        run_once(args.dataset, args.simplify_mm, args.precision_mm, args.dpi)
        for _ in range(args.repeats)
    ]
    payload = {"repeat_count": len(runs), "reproducible": len({r["sha256"] for r in runs}) == 1,
               "runs": runs}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(json.dumps({"reproducible": payload["reproducible"], **runs[0]["summary"]}, indent=2))


if __name__ == "__main__":
    main()
