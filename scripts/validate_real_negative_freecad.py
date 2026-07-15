"""Real washer scan -> filled negative silhouette -> offset -> valid Pad."""

from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import FreeCAD as App

from scan2sketch.core.external_backend import ExternalOpenCVBackend
from scan2sketch.core.offset import offset_scan_geometry
from scan2sketch.freecad.document import create_body
from scan2sketch.freecad.pad_writer import create_pad
from scan2sketch.freecad.sketch_writer import create_scan_sketch
from scan2sketch.ui.start_dialog import StartOptions
from scan2sketch.workflow import analyze_start_options


options = StartOptions(
    image_path=Path.home() / "Downloads" / "Scan_20260714 (2).png",
    mode="negative",
    dpi=300.0,
    xy_allowance_mm=0.20,
    inner_contours="ignore",
    create_pad=True,
    pad_height_mm=4.0,
)
workflow = analyze_start_options(options, ExternalOpenCVBackend(ROOT))
source = workflow.analysis.geometry
target = offset_scan_geometry(source, options.xy_allowance_mm)

source_points = source.outer_loops[0].normalized_points()
target_points = target.outer_loops[0].normalized_points()
source_width = max(point.x_mm for point in source_points) - min(
    point.x_mm for point in source_points
)
target_width = max(point.x_mm for point in target_points) - min(
    point.x_mm for point in target_points
)

document = App.newDocument("Scan2SketchRealNegative")
body = create_body(document)
sketch = create_scan_sketch(document, body, target, "ScanSketch_NEGATIV_XY0.20")
pad = create_pad(document, body, sketch, options.pad_height_mm, "ScanPad_NEGATIV_XY0.20")
document.recompute()
report = {
    "image": str(options.image_path),
    "source_width_mm": source_width,
    "target_width_mm": target_width,
    "width_growth_mm": target_width - source_width,
    "inner_loops_after_policy": len(source.inner_loops),
    "hole_circles_after_policy": sum(circle.is_hole for circle in source.circles),
    "sketch_geometry_count": sketch.GeometryCount,
    "sketch_shape_valid": sketch.Shape.isValid(),
    "pad_succeeded": pad.succeeded,
    "pad_shape_valid": bool(pad.pad and pad.pad.Shape.isValid()),
    "solid_count": len(pad.pad.Shape.Solids) if pad.pad else 0,
}
path = ROOT / "build" / "real-negative-freecad.json"
path.write_text(json.dumps(report, indent=2), encoding="utf-8")
print(json.dumps(report, indent=2))
App.closeDocument(document.Name)
