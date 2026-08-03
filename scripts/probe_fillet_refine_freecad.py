import json
import sys
from pathlib import Path

import FreeCAD as App

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scan2sketch.core.models import scan_geometry_from_dict
from scan2sketch.freecad.document import create_body
from scan2sketch.freecad.pad_writer import create_pad
from scan2sketch.freecad.sketch_writer import create_scan_sketch


data = json.loads((ROOT / "build/production-suite/wrench-source-geometry.json").read_text(encoding="utf-8"))
result = scan_geometry_from_dict(data)
doc = App.newDocument("FilletProbe")
body = create_body(doc, "ProbeBody")
sketch = create_scan_sketch(doc, body, result, name="Probe")
pad_result = create_pad(doc, body, sketch, 3.0, name="Pad")
assert pad_result.succeeded, pad_result.message
pad = pad_result.pad
doc.recompute()
print("props-refine", "Refine" in pad.PropertiesList, getattr(pad, "Refine", None))
print("before", len(pad.Shape.Edges), pad.Shape.isValid())
if "Refine" in pad.PropertiesList:
    pad.Refine = True
    doc.recompute()
print("after", len(pad.Shape.Edges), pad.Shape.isValid())
for index, edge in enumerate(pad.Shape.Edges):
    bbox = edge.BoundBox
    center = edge.CenterOfMass
    print(index, round(edge.Length, 4), round(bbox.ZLength, 4), round(center.z, 4), edge.Curve.TypeId)
for label, edges in (
    ("top", [edge for edge in pad.Shape.Edges if edge.BoundBox.ZLength < 1e-7 and edge.CenterOfMass.z > 2.9]),
    ("bottom", [edge for edge in pad.Shape.Edges if edge.BoundBox.ZLength < 1e-7 and edge.CenterOfMass.z < 0.1]),
):
    print(label, len(edges))
    for radius in (0.05, 0.1):
        try:
            fillet = pad.Shape.makeFillet(radius, edges)
            print("fillet", radius, "ok", fillet.isValid(), len(fillet.Edges))
            assert fillet.isValid()
        except Exception as error:
            print("fillet", radius, "FAIL", repr(error))
App.closeDocument("FilletProbe")
