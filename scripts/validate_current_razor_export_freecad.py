from pathlib import Path
import json
import math
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import FreeCAD as App
import Part

from scan2sketch.core.models import scan_geometry_from_dict
from scan2sketch.freecad.document import create_body
from scan2sketch.freecad.pad_writer import create_pad
from scan2sketch.freecad.sketch_writer import create_scan_sketch

payload = json.loads((ROOT / "build/razor-current-profile.json").read_text(encoding="utf-8"))
geometry = scan_geometry_from_dict(payload["geometry"])
canonical = geometry.outer_loops[0].normalized_points()
polygon_edges = [Part.makeLine(App.Vector(point.x_mm, point.y_mm, 0),
                               App.Vector(canonical[(index + 1) % len(canonical)].x_mm,
                                          canonical[(index + 1) % len(canonical)].y_mm, 0))
                 for index, point in enumerate(canonical)]
canonical_face = Part.Face(Part.Wire(polygon_edges))
document = App.newDocument("CurrentRazorExport")
try:
    body = create_body(document)
    sketch = create_scan_sketch(document, body, geometry, "Razor")
    document.recompute()
    assert len(sketch.Shape.Wires) == 1
    sketch_face = Part.Face(sketch.Shape.Wires[0])
    difference = canonical_face.cut(sketch_face).Area + sketch_face.cut(canonical_face).Area
    common_area = canonical_face.common(sketch_face).Area
    pad = create_pad(document, body, sketch, 3.0, "Pad")
    assert pad.succeeded, pad.message
    top_faces = [face for face in pad.pad.Shape.Faces
                 if face.BoundBox.ZMin > 2.999 and abs(face.normalAt(0, 0).z) > 0.99]
    assert len(top_faces) == 1
    top_area_error = abs(top_faces[0].Area - sketch_face.Area)
    assert difference / canonical_face.Area < 0.0001, difference
    assert top_area_error < 1e-8, top_area_error
    print(json.dumps({
        "canonical_area_mm2": canonical_face.Area,
        "sketch_area_mm2": sketch_face.Area,
        "symmetric_difference_mm2": difference,
        "common_area_mm2": common_area,
        "difference_fraction": difference / canonical_face.Area,
        "canonical_bbox": [canonical_face.BoundBox.XMin, canonical_face.BoundBox.YMin,
                           canonical_face.BoundBox.XMax, canonical_face.BoundBox.YMax],
        "sketch_bbox": [sketch_face.BoundBox.XMin, sketch_face.BoundBox.YMin,
                        sketch_face.BoundBox.XMax, sketch_face.BoundBox.YMax],
        "sketch_geometry_count": sketch.GeometryCount,
        "arc_count": sum(item.__class__.__name__ == "ArcOfCircle" for item in sketch.Geometry),
        "top_face_area_error_mm2": top_area_error,
        "pad_valid": pad.pad.Shape.isValid(),
    }, indent=2))
finally:
    App.closeDocument(document.Name)
