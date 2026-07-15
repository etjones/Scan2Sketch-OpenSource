"""Validate a serialized neutral Scan2Sketch result in real FreeCAD/OCC."""

from __future__ import annotations

import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import FreeCAD as App
import Part

from scan2sketch.core.models import CircleMM, ContourLoop, PointMM, ScanGeometry
from scan2sketch.freecad.pad_writer import create_pad
from scan2sketch.freecad.sketch_writer import create_scan_sketch


source = Path(
    os.environ.get(
        "SCAN2SKETCH_SOURCE",
        str(ROOT / "build" / "bench-real" / "washer-v7" / "nut_analysis.json"),
    )
)
payload = json.loads(source.read_text(encoding="utf-8"))
data = payload.get("geometry", payload)


def point(value):
    return PointMM(float(value["x_mm"]), float(value["y_mm"]))


outer_loops = [
    ContourLoop([point(value) for value in loop["points"]], is_hole=False)
    for loop in data["outer_loops"]
]
inner_loops = [
    ContourLoop([point(value) for value in loop["points"]], is_hole=True)
    for loop in data["inner_loops"]
]
circles = [
    CircleMM(
        point(value["center"]),
        float(value["radius_mm"]),
        bool(value["is_hole"]),
        value.get("rms_residual_mm"),
        value.get("max_residual_mm"),
    )
    for value in data["circles"]
]
geometry = ScanGeometry(float(data["mm_per_pixel"]), outer_loops, inner_loops, circles)

document = App.newDocument("Scan2SketchNeutralValidation")
body = document.addObject("PartDesign::Body", "Body")
sketch = create_scan_sketch(document, body, geometry, "ScanSketch_BENCHMARK")
pad = create_pad(document, body, sketch, 3.6, "ScanPad_BENCHMARK")

outer_circles = [circle for circle in circles if not circle.is_hole]
if outer_loops:
    outer = outer_loops[0]
    vectors = [App.Vector(value.x_mm, value.y_mm, 0) for value in outer.points]
    face = Part.Face(Part.makePolygon(vectors + [vectors[0]]))
elif len(outer_circles) == 1:
    outer = outer_circles[0]
    face = Part.Face(
        Part.Wire(
            [Part.makeCircle(outer.radius_mm, App.Vector(outer.center.x_mm, outer.center.y_mm, 0))]
        )
    )
else:
    raise ValueError("Validierung erwartet genau eine unterstützte Außenkontur.")
for circle in circles:
    if circle.is_hole:
        hole = Part.Face(
            Part.Wire(
                [Part.makeCircle(circle.radius_mm, App.Vector(circle.center.x_mm, circle.center.y_mm, 0))]
            )
        )
        face = face.cut(hole)

report = {
    "source": str(source),
    "sketch_geometry_count": sketch.GeometryCount,
    "outer_loop_count": len(outer_loops) + sum(not circle.is_hole for circle in circles),
    "inner_loop_count": len(inner_loops) + sum(circle.is_hole for circle in circles),
    "face_valid": face.isValid(),
    "face_area_mm2": face.Area,
    "pad_succeeded": pad.succeeded,
    "pad_valid": bool(pad.pad and pad.pad.Shape.isValid()),
    "pad_solid_count": len(pad.pad.Shape.Solids) if pad.pad else 0,
    "sketch_preserved": document.getObject(sketch.Name) is not None,
}
target = source.with_name("freecad_validation.json")
target.write_text(json.dumps(report, indent=2), encoding="utf-8")
print(json.dumps(report, indent=2))
App.closeDocument(document.Name)
