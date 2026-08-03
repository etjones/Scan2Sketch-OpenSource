"""Regression: a reviewed smart contour reaches the pad without drift."""

import json
import sys
from pathlib import Path

import FreeCAD as App

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scan2sketch.core.correction_session import CorrectionSession
from scan2sketch.core.models import scan_geometry_from_dict
from scan2sketch.freecad.document import create_body
from scan2sketch.freecad.pad_writer import create_pad
from scan2sketch.freecad.sketch_writer import create_scan_sketch


source = ROOT / "build/production-suite/wrench-source-geometry.json"
geometry = scan_geometry_from_dict(json.loads(source.read_text(encoding="utf-8")))
session = CorrectionSession(geometry)
plan = session.start_segment_hybrid()
for section in plan["sections"]:
    session.preview_segment_hybrid_candidate(
        section["id"], section["recommended_candidate_id"]
    )
session.apply_segment_hybrid()

document = App.newDocument("LocalEdgeRegression")
try:
    body = create_body(document, "Body")
    sketch = create_scan_sketch(document, body, session.geometry, "LocalEdges")
    pad_result = create_pad(document, body, sketch, 3.0, "Pad")
    assert pad_result.succeeded, pad_result.message
    pad = pad_result.pad
    document.recompute()
    reviewed_count = len(plan["sections"])
    applied_points = session.geometry.outer_loops[0].normalized_points()
    assert sketch.GeometryCount == len(applied_points), (
        sketch.GeometryCount, len(applied_points)
    )
    for expected, edge in zip(applied_points, sketch.Geometry):
        assert abs(edge.StartPoint.x - expected.x_mm) < 1e-9
        assert abs(edge.StartPoint.y - expected.y_mm) < 1e-9
    top_edges = [
        edge for edge in pad.Shape.Edges
        if edge.BoundBox.ZLength < 1e-7 and edge.CenterOfMass.z > 2.9
    ]
    assert top_edges
    successful_local_fillets = 0
    for edge in top_edges:
        try:
            fillet = pad.Shape.makeFillet(0.05, [edge])
            successful_local_fillets += int(fillet.isValid())
        except Exception:
            pass
    assert successful_local_fillets >= 1
    print(json.dumps({
        "reviewed_smart_segments": reviewed_count,
        "confirmed_preview_points": len(applied_points),
        "sketch_edges": sketch.GeometryCount,
        "top_local_edges": len(top_edges),
        "successful_individual_fillets": successful_local_fillets,
    }))
finally:
    App.closeDocument(document.Name)
