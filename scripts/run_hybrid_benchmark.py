"""Run the integrated hybrid backend on the real local benchmark scans."""

from pathlib import Path
import json
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scan2sketch.core.backends import AnalysisSettings
from scan2sketch.core.calibration import Calibration
from scan2sketch.core.hybrid_backend import HybridSAMOpenCVBackend


CASES = [
    ("nut", Path.home() / "Downloads" / "Scan_20260713 (2).png", (96, 705)),
    ("washer", Path.home() / "Downloads" / "Scan_20260714 (2).png", (590, 976)),
    ("square", Path.home() / "Downloads" / "Scan_20260714 (3).png", (820, 1780)),
    ("wrench", Path.home() / "Downloads" / "Scan_20260714 (4).png", (1040, 1700)),
]

output = ROOT / "build" / "hybrid-benchmark"
output.mkdir(parents=True, exist_ok=True)
backend = HybridSAMOpenCVBackend(ROOT / "build" / "models" / "sam_vit_b_01ec64.pth")
calibration = Calibration.from_dpi(300.0)
report = {"backend": backend.name, "cases": []}
for name, image_path, selection_point in CASES:
    started = time.perf_counter()
    result = backend.analyze(
        image_path,
        calibration,
        AnalysisSettings(simplify_tolerance_mm=0.20),
        selection_point_px=selection_point,
    )
    case_dir = output / name
    case_dir.mkdir(parents=True, exist_ok=True)
    backend.sam.render_overlay(image_path, result, case_dir / "overlay.png")
    (case_dir / "geometry.json").write_text(result.geometry.to_json(), encoding="utf-8")
    item = {
        "name": name,
        "seconds": time.perf_counter() - started,
        "predicted_iou": result.diagnostics["selected_predicted_iou"],
        "valid": result.diagnostics["validation"]["valid"],
        "outer_points": [len(loop.points) for loop in result.geometry.outer_loops],
        "inner_points": [len(loop.points) for loop in result.geometry.inner_loops],
        "circle_count": len(result.geometry.circles),
        "prompt_bbox_px": result.diagnostics["prompt_bbox_px"],
    }
    report["cases"].append(item)
    print(item, flush=True)
(output / "summary.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
