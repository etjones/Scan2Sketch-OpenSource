"""Validate full-scan ROI outputs as real FreeCAD sketches and pads."""

from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import FreeCAD as App

from scan2sketch.core.models import scan_geometry_from_dict
from scan2sketch.core.validation import validate_scan_geometry
from scan2sketch.freecad.document import create_body
from scan2sketch.freecad.pad_writer import create_pad
from scan2sketch.freecad.sketch_writer import create_scan_sketch


folder = ROOT / "build" / "roi-production"
inputs = {
    "nut": json.loads((folder / "nut.json").read_text(encoding="utf-8"))[
        "geometry"
    ],
    "wrench": json.loads(
        (folder / "wrench-geometry.json").read_text(encoding="utf-8")
    ),
}
report = {}
for name, payload in inputs.items():
    geometry = scan_geometry_from_dict(payload)
    validation = validate_scan_geometry(geometry)
    assert validation.valid, [
        (issue.code, issue.message) for issue in validation.issues
    ]
    document = App.newDocument(f"ROI_{name}")
    try:
        body = create_body(document)
        sketch = create_scan_sketch(
            document, body, geometry, f"ROI_{name}_Sketch"
        )
        document.recompute()
        pad = create_pad(document, body, sketch, 4.0, f"ROI_{name}_Pad")
        document.recompute()
        assert sketch.Shape.isValid()
        assert pad.succeeded and pad.pad.Shape.isValid()
        assert len(pad.pad.Shape.Solids) == 1
        report[name] = {
            "geometry_count": sketch.GeometryCount,
            "pad_valid": True,
            "solid_count": 1,
        }
    finally:
        App.closeDocument(document.Name)
print(json.dumps({"success": True, "cases": report}))
