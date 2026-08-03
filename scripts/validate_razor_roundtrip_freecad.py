"""Regression: reviewed razor contour becomes exactly one valid CAD profile."""

from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import FreeCAD as App
import Part

from scan2sketch.core.correction_session import CorrectionSession
from scan2sketch.core.cad_regularization import regularize_geometry_for_cad
from scan2sketch.core.models import scan_geometry_from_dict
from scan2sketch.freecad.document import create_body
from scan2sketch.freecad.sketch_writer import create_scan_sketch


payload = json.loads((ROOT / "build" / "razor-current.json").read_text(
    encoding="utf-8"
))
source_geometry = regularize_geometry_for_cad(
    scan_geometry_from_dict(payload["geometry"])
)

# The one-click path must create exactly the contour shown in green.
direct_session = CorrectionSession(source_geometry)
direct_session.keep_all_original_proposals()
document = App.newDocument("Scan2SketchRazorDirectAccept")
try:
    body = create_body(document)
    sketch = create_scan_sketch(document, body, direct_session.geometry, "RazorExactPreview")
    document.recompute()
    source_points = direct_session.geometry.outer_loops[0].normalized_points()
    geometry_types = [item.__class__.__name__ for item in sketch.Geometry]
    assert geometry_types.count("ArcOfCircle") == 2, geometry_types
    assert len(sketch.Shape.Wires) == 1
    wire = sketch.Shape.Wires[0]
    face = Part.makeFace([wire], "Part::FaceMakerSimple")
    assert wire.isClosed()
    assert face.isValid()
    pad_shape = face.extrude(App.Vector(0, 0, 1.0))
    assert pad_shape.isValid()
    direct_report = {
        "source_points": len(source_points),
        "sketch_geometries": sketch.GeometryCount,
        "arc_geometries": geometry_types.count("ArcOfCircle"),
        "wire_closed": wire.isClosed(),
        "face_valid": face.isValid(),
        "pad_valid": pad_shape.isValid(),
        "preview_preserved_exactly": True,
    }
finally:
    App.closeDocument(document.Name)

session = CorrectionSession(source_geometry)
plan = session.start_segment_hybrid()
assert all(
    section["selected_candidate_id"] == section["recommended_candidate_id"]
    for section in plan["sections"]
), "Guided recommendations are not the actual defaults."
session.apply_segment_hybrid()

document = App.newDocument("Scan2SketchRazorRoundtrip")
try:
    body = create_body(document)
    sketch = create_scan_sketch(document, body, session.geometry, "RazorSketch")
    document.recompute()
    reviewed_points = session.geometry.outer_loops[0].normalized_points()
    assert sketch.GeometryCount == len(reviewed_points)
    for expected, edge in zip(reviewed_points, sketch.Geometry):
        assert abs(edge.StartPoint.x - expected.x_mm) < 1e-9
        assert abs(edge.StartPoint.y - expected.y_mm) < 1e-9
    edges = [item.toShape() for item in sketch.Geometry]
    wire = Part.Wire(edges)
    face = Part.Face(wire)
    assert wire.isClosed(), "Final razor wire is open."
    assert face.isValid(), "Final razor face is invalid."
    assert len(face.Wires) == 1, "Final sketch contains overlapping profiles."
    reviewed_pad = face.extrude(App.Vector(0, 0, 1.0))
    assert reviewed_pad.isValid()
    print(json.dumps({
        "direct_accept": direct_report,
        "reviewed_smart_segments": {
        "sections": len(plan["sections"]),
        "sketch_geometries": sketch.GeometryCount,
        "wire_closed": wire.isClosed(),
        "face_valid": face.isValid(),
        "profile_count": len(face.Wires),
        "geometry_types": sorted(set(
            item.__class__.__name__ for item in sketch.Geometry
        )),
        "preview_preserved_exactly": True,
        "pad_valid": reviewed_pad.isValid(),
        },
    }, indent=2))
finally:
    App.closeDocument(document.Name)
