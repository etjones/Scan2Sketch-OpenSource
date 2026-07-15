"""Headless proof: 13 mm hexagon + 0.20 mm allowance -> valid Pad."""

from pathlib import Path
import json
import math
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import FreeCAD as App

from scan2sketch.core.models import ContourLoop, PointMM, ScanGeometry
from scan2sketch.core.offset import offset_scan_geometry
from scan2sketch.core.validation import validate_scan_geometry
from scan2sketch.freecad.document import create_body
from scan2sketch.freecad.pad_writer import create_pad
from scan2sketch.freecad.sketch_writer import create_scan_sketch


radius = 13.0 / math.sqrt(3.0)
source = ScanGeometry(
    0.05,
    [
        ContourLoop(
            [
                PointMM(
                    radius * math.cos(math.radians(30 + index * 60)),
                    radius * math.sin(math.radians(30 + index * 60)),
                )
                for index in range(6)
            ]
        )
    ],
)
target = offset_scan_geometry(source, 0.20)
width = max(point.x_mm for point in target.outer_loops[0].points) - min(
    point.x_mm for point in target.outer_loops[0].points
)
validation = validate_scan_geometry(target)

document = App.newDocument("Scan2SketchNegativeOffset")
body = create_body(document)
sketch = create_scan_sketch(
    document, body, target, "ScanSketch_NEGATIV_XY0.20"
)
pad = create_pad(document, body, sketch, 4.0, "ScanPad_NEGATIV_XY0.20")
document.recompute()
report = {
    "source_width_mm": 13.0,
    "allowance_per_side_mm": 0.20,
    "target_width_mm": width,
    "neutral_geometry_valid": validation.valid,
    "sketch_geometry_count": sketch.GeometryCount,
    "sketch_shape_valid": sketch.Shape.isValid(),
    "pad_succeeded": pad.succeeded,
    "pad_shape_valid": bool(pad.pad and pad.pad.Shape.isValid()),
    "solid_count": len(pad.pad.Shape.Solids) if pad.pad else 0,
}
target_path = ROOT / "build" / "negative-offset-freecad.json"
target_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
print(json.dumps(report, indent=2))
App.closeDocument(document.Name)
