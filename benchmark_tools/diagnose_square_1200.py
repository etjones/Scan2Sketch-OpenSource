"""Compare every hybrid mask against the measured 1200 dpi square."""

from pathlib import Path
import json
import sys

import cv2

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scan2sketch.core.backends import AnalysisSettings
from scan2sketch.core.calibration import Calibration
from scan2sketch.core.triple_hybrid_backend import TripleHybridBackend
from scan2sketch.core.boundary_refinement import snap_mask_to_first_edge


def dimensions(mask, mm_per_pixel):
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    contour = max(contours, key=cv2.contourArea)
    return sorted(float(value) * mm_per_pixel for value in cv2.minAreaRect(contour)[1])


calibration = Calibration.from_dpi(1200.0)
backend = TripleHybridBackend(
    ROOT / "build/models/sam_vit_b_01ec64.pth",
    ROOT / "build/models/sam_hq_vit_tiny.pth",
)
result, fused, sources = backend.analyze_with_mask(
    ROOT / "build/real-1200-roi/square.png",
    calibration,
    AnalysisSettings(simplify_tolerance_mm=0.03),
    selection_point_px=(1423, 1218),
)
output = ROOT / "build/real-1200-diagnosis"
output.mkdir(parents=True, exist_ok=True)
image = cv2.imread(str(ROOT / "build/real-1200-roi/square.png"))
refined_fused, refined_diagnostics = snap_mask_to_first_edge(
    cv2, __import__("numpy"), image, fused,
    maximum_movement_px=1.5 / calibration.mm_per_pixel,
    mm_per_pixel=calibration.mm_per_pixel,
)
report = {}
for name, mask in {**sources, "fused": fused, "refined-fused": refined_fused}.items():
    cv2.imwrite(str(output / f"square-{name}.png"), mask)
    report[name] = dimensions(mask, calibration.mm_per_pixel)
report["measured_mm"] = [25.70, 25.85]
report["fusion"] = result.diagnostics["fusion"]
report["refined_diagnostics"] = refined_diagnostics.__dict__
(output / "square-report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
print(json.dumps(report, indent=2))
