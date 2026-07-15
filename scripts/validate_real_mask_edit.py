"""Validate one explicit mask correction on the real washer scan."""

from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scan2sketch.core.backends import AnalysisSettings
from scan2sketch.core.calibration import Calibration
from scan2sketch.core.opencv_backend import OpenCVBackend
from scan2sketch.core.validation import validate_scan_geometry


image_path = Path.home() / "Downloads" / "Scan_20260714 (2).png"
output = ROOT / "build" / "real-mask-edit"
output.mkdir(parents=True, exist_ok=True)
calibration = Calibration.from_dpi(300.0)
backend = OpenCVBackend()
settings = AnalysisSettings(simplify_tolerance_mm=0.20)

before = backend.analyze(image_path, calibration, settings)
edit = {
    "operation": "remove",
    "x_px": 835.0,
    "y_px": 875.0,
    "radius_mm": 1.50,
    "radius_px": 1.50 / calibration.mm_per_pixel,
}
after = backend.analyze(image_path, calibration, settings, mask_edits=[edit])
before_report = validate_scan_geometry(before.geometry)
after_report = validate_scan_geometry(after.geometry)
backend.render_overlay(image_path, before, output / "before.png")
backend.render_overlay(image_path, after, output / "after-remove.png")
before_image = backend.cv2.imread(str(output / "before.png"))
after_image = backend.cv2.imread(str(output / "after-remove.png"))
backend.cv2.imwrite(str(output / "before-detail.png"), before_image[700:1050, 520:930])
backend.cv2.imwrite(str(output / "after-remove-detail.png"), after_image[700:1050, 520:930])

before_points = [
    [(point.x_mm, point.y_mm) for point in loop.normalized_points()]
    for loop in before.geometry.outer_loops
]
after_points = [
    [(point.x_mm, point.y_mm) for point in loop.normalized_points()]
    for loop in after.geometry.outer_loops
]

report = {
    "image": str(image_path),
    "edit": edit,
    "before": {
        "valid": before_report.valid,
        "outer_points": [len(loop.normalized_points()) for loop in before.geometry.outer_loops],
        "circles": len(before.geometry.circles),
    },
    "after": {
        "valid": after_report.valid,
        "outer_points": [len(loop.normalized_points()) for loop in after.geometry.outer_loops],
        "circles": len(after.geometry.circles),
        "stored_mask_edits": after.geometry.metadata.get("mask_edits"),
    },
    "outer_geometry_changed": before_points != after_points,
}
(output / "report.json").write_text(
    json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
)
print(json.dumps(report, indent=2, ensure_ascii=False))
