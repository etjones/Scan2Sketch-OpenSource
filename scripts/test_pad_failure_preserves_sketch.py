"""Deliberately fail optional padding and prove the committed sketch survives."""

from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import FreeCAD as App

from scan2sketch.core.models import ContourLoop, PointMM, ScanGeometry
from scan2sketch.freecad.pad_writer import create_pad
from scan2sketch.freecad.sketch_writer import create_scan_sketch


document = App.newDocument("Scan2SketchPadFailure")
body = document.addObject("PartDesign::Body", "Body")
geometry = ScanGeometry(
    mm_per_pixel=0.1,
    outer_loops=[
        ContourLoop(
            points=[
                PointMM(0, 0),
                PointMM(10, 0),
                PointMM(10, 10),
                PointMM(0, 10),
            ]
        )
    ],
)
sketch = create_scan_sketch(document, body, geometry, "PersistentSketch")
result = create_pad(document, body, sketch, 0.0, "MustNotExist")
report = {
    "pad_succeeded": result.succeeded,
    "message": result.message,
    "sketch_still_in_document": document.getObject("PersistentSketch") is not None,
    "sketch_geometry_count": sketch.GeometryCount,
    "failed_pad_absent": document.getObject("MustNotExist") is None,
}
print(json.dumps(report, indent=2))
if result.succeeded or not all(
    [report["sketch_still_in_document"], report["failed_pad_absent"]]
):
    raise RuntimeError("Pad-Fehlerbehandlung hat die Skizze nicht korrekt erhalten.")
App.closeDocument(document.Name)
