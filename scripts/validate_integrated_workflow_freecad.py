"""Headless proof of the integrated start-options to Pad workflow."""

from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import FreeCAD as App

from scan2sketch.core.external_backend import ExternalOpenCVBackend
from scan2sketch.freecad.document import create_body
from scan2sketch.freecad.pad_writer import create_pad
from scan2sketch.freecad.sketch_writer import create_scan_sketch
from scan2sketch.ui.start_dialog import StartOptions
from scan2sketch.workflow import analyze_start_options


options = StartOptions(
    image_path=Path.home() / "Downloads" / "Scan_20260713 (2).png",
    mode="original",
    dpi=300.0,
    xy_allowance_mm=0.0,
    inner_contours="keep",
    create_pad=True,
    pad_height_mm=3.6,
)
backend = ExternalOpenCVBackend(ROOT)
workflow = analyze_start_options(options, backend)
document = App.newDocument("Scan2SketchIntegratedWorkflow")
body = create_body(document)
sketch = create_scan_sketch(
    document, body, workflow.analysis.geometry, "ScanSketch_INTEGRATED"
)
pad = create_pad(document, body, sketch, options.pad_height_mm, "ScanPad_INTEGRATED")
report = {
    "image": str(options.image_path),
    "calibration_mm_per_pixel": workflow.calibration.mm_per_pixel,
    "analysis_valid": workflow.analysis.diagnostics["validation"]["valid"],
    "outer_count": len(workflow.analysis.geometry.outer_loops),
    "circle_count": len(workflow.analysis.geometry.circles),
    "sketch_geometry_count": sketch.GeometryCount,
    "sketch_shape_valid": sketch.Shape.isValid(),
    "pad_succeeded": pad.succeeded,
    "pad_valid": bool(pad.pad and pad.pad.Shape.isValid()),
    "pad_solid_count": len(pad.pad.Shape.Solids) if pad.pad else 0,
}
target = ROOT / "build" / "integrated-workflow-freecad.json"
target.write_text(json.dumps(report, indent=2), encoding="utf-8")
print(json.dumps(report, indent=2))
App.closeDocument(document.Name)
