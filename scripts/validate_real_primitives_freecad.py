"""Validate explicitly selected OpenCV primitive candidates with FreeCAD/OCC."""

from __future__ import annotations

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import FreeCAD as App
import Part

from scan2sketch.core.models import CircleMM, ContourLoop, PointMM, ScanGeometry
from scan2sketch.freecad.sketch_writer import create_scan_sketch
from scan2sketch.freecad.pad_writer import create_pad


source = ROOT / "build" / "opencv-real" / "nut_analysis.json"
payload = json.loads(source.read_text(encoding="utf-8"))
candidate = payload["diagnostics"]["hexagon_candidate"]
circle_data = payload["geometry"]["circles"][0]
outer = ContourLoop(
    points=[PointMM(float(x), float(y)) for x, y in candidate["vertices_mm"]]
)
circle = CircleMM(
    center=PointMM(
        float(circle_data["center"]["x_mm"]),
        float(circle_data["center"]["y_mm"]),
    ),
    radius_mm=float(circle_data["radius_mm"]),
    is_hole=True,
    rms_residual_mm=circle_data["rms_residual_mm"],
    max_residual_mm=circle_data["max_residual_mm"],
)
geometry = ScanGeometry(
    mm_per_pixel=float(payload["geometry"]["mm_per_pixel"]),
    outer_loops=[outer],
    circles=[circle],
    metadata={"candidate_explicitly_selected_for_spike": True},
)

document = App.newDocument("Scan2SketchRealPrimitiveValidation")
body = document.addObject("PartDesign::Body", "Body")
sketch = create_scan_sketch(document, body, geometry, "ScanSketch_REAL_TEST")
pad_result = create_pad(document, body, sketch, 3.6, "ScanPad_REAL_TEST")
outer_vectors = [App.Vector(point.x_mm, point.y_mm, 0) for point in outer.points]
outer_wire = Part.makePolygon(outer_vectors + [outer_vectors[0]])
outer_face = Part.Face(outer_wire)
circle_edge = Part.makeCircle(
    circle.radius_mm,
    App.Vector(circle.center.x_mm, circle.center.y_mm, 0),
)
inner_wire = Part.Wire([circle_edge])
inner_face = Part.Face(inner_wire)
face_with_hole = outer_face.cut(inner_face)
solid = face_with_hole.extrude(App.Vector(0, 0, 3.6))
report = {
    "source": str(source),
    "sketch_geometry_count": sketch.GeometryCount,
    "expected_geometry_count": 7,
    "outer_wire_closed": outer_wire.isClosed(),
    "inner_wire_closed": inner_wire.isClosed(),
    "outer_face_valid": outer_face.isValid(),
    "face_with_hole_valid": face_with_hole.isValid(),
    "face_count": len(face_with_hole.Faces),
    "face_area_mm2": face_with_hole.Area,
    "test_height_mm": 3.6,
    "solid_valid": solid.isValid(),
    "solid_count": len(solid.Solids),
    "partdesign_pad_succeeded": pad_result.succeeded,
    "partdesign_pad_message": pad_result.message,
    "partdesign_pad_type_id": pad_result.pad.TypeId if pad_result.pad else None,
    "partdesign_pad_valid": pad_result.pad.Shape.isValid() if pad_result.pad else False,
    "partdesign_pad_solid_count": len(pad_result.pad.Shape.Solids) if pad_result.pad else 0,
    "sketch_still_in_document": document.getObject(sketch.Name) is not None,
    "hexagon_across_flats_mm": candidate["across_flats_mm"],
    "hexagon_rms_residual_mm": candidate["rms_residual_mm"],
    "hexagon_max_residual_mm": candidate["max_residual_mm"],
    "hole_diameter_mm": circle.radius_mm * 2.0,
    "hole_rms_residual_mm": circle.rms_residual_mm,
    "hole_max_residual_mm": circle.max_residual_mm,
}
target = ROOT / "build" / "opencv-real" / "freecad_primitive_validation.json"
target.write_text(json.dumps(report, indent=2), encoding="utf-8")
print(json.dumps(report, indent=2))
App.closeDocument(document.Name)
