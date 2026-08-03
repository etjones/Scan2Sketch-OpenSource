"""Measure OCC fillet/chamfer success for every selectable pad edge."""

from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import FreeCAD as App

from scan2sketch.core.correction_session import CorrectionSession
from scan2sketch.core.models import scan_geometry_from_dict
from scan2sketch.freecad.document import create_body
from scan2sketch.freecad.pad_writer import create_pad
from scan2sketch.freecad.sketch_writer import create_scan_sketch


def attempt(shape, operation, radius, edge):
    try:
        result = getattr(shape, operation)(radius, [edge])
        return bool(result and not result.isNull() and result.isValid())
    except Exception:
        return False


summary = []
for case_name in ("nut", "washer", "wrench"):
    source = ROOT / "build" / "production-suite" / f"{case_name}-source-geometry.json"
    geometry = scan_geometry_from_dict(json.loads(source.read_text(encoding="utf-8")))
    session = CorrectionSession(geometry)
    if session.geometry.outer_loops:
        session.start_segment_hybrid()
        session.apply_segment_hybrid()
    document = App.newDocument(f"EdgeMatrix_{case_name}")
    try:
        body = create_body(document, "Body")
        sketch = create_scan_sketch(document, body, session.geometry, "Sketch")
        pad_result = create_pad(document, body, sketch, 3.0, "Pad")
        assert pad_result.succeeded, pad_result.message
        document.recompute()
        shape = pad_result.pad.Shape
        assert shape.isValid()
        groups = {
            "vertical": [edge for edge in shape.Edges if edge.BoundBox.ZLength > 2.9],
            "top": [
                edge for edge in shape.Edges
                if edge.BoundBox.ZLength < 1e-7 and edge.CenterOfMass.z > 2.9
            ],
            "bottom": [
                edge for edge in shape.Edges
                if edge.BoundBox.ZLength < 1e-7 and edge.CenterOfMass.z < 0.1
            ],
        }
        results = {}
        for group_name, edges in groups.items():
            results[group_name] = {"edge_count": len(edges)}
            for operation in ("makeFillet", "makeChamfer"):
                results[group_name][operation] = {
                    str(radius): sum(
                        attempt(shape, operation, radius, edge) for edge in edges
                    )
                    for radius in (0.02, 0.05, 0.10, 0.20)
                }
        summary.append({
            "case": case_name,
            "sketch_geometries": sketch.GeometryCount,
            "shape_edges": len(shape.Edges),
            "results": results,
        })
    finally:
        App.closeDocument(document.Name)

print(json.dumps(summary, indent=2))
