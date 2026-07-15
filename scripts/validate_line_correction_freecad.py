"""Validate selected wavy run -> one line -> FreeCAD sketch -> pad."""

from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import FreeCAD as App

from scan2sketch.core.correction_session import CorrectionSession
from scan2sketch.core.models import ContourLoop, PointMM, ScanGeometry
from scan2sketch.freecad.pad_writer import create_pad
from scan2sketch.freecad.sketch_writer import create_scan_sketch


geometry = ScanGeometry(
    0.1,
    [
        ContourLoop(
            [
                PointMM(0, 0),
                PointMM(20, 0),
                PointMM(20.05, 4),
                PointMM(19.96, 8),
                PointMM(20.04, 12),
                PointMM(19.98, 16),
                PointMM(20, 20),
                PointMM(0, 20),
            ]
        )
    ],
)
session = CorrectionSession(geometry)
proposal = session.add_outer_line_proposal(0, 1, 6)
session.accept_primitive_proposal(proposal["id"])
corrected = session.geometry

document = App.newDocument("Scan2SketchLineCorrection")
body = document.addObject("PartDesign::Body", "Body")
sketch = create_scan_sketch(document, body, corrected, "ScanSketch_LINE_TEST")
pad = create_pad(document, body, sketch, 3.6, "ScanPad_LINE_TEST")
report = {
    "original_points": 8,
    "corrected_points": len(corrected.outer_loops[0].points),
    "line_rms_residual_mm": proposal["line"]["rms_residual_mm"],
    "line_max_residual_mm": proposal["line"]["max_residual_mm"],
    "sketch_geometry_count": sketch.GeometryCount,
    "pad_succeeded": pad.succeeded,
    "pad_valid": bool(pad.pad and pad.pad.Shape.isValid()),
    "pad_solid_count": len(pad.pad.Shape.Solids) if pad.pad else 0,
}
target = ROOT / "build" / "freecad-line-correction.json"
target.parent.mkdir(parents=True, exist_ok=True)
target.write_text(json.dumps(report, indent=2), encoding="utf-8")
print(json.dumps(report, indent=2))
App.closeDocument(document.Name)
