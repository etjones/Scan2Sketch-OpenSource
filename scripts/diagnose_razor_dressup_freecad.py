"""Diagnose fillet/chamfer limits on the real direct-accept razor pad."""

from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import FreeCAD as App

from scan2sketch.core.correction_session import CorrectionSession
from scan2sketch.core.models import scan_geometry_from_dict
from scan2sketch.core.cad_regularization import regularize_geometry_for_cad
from scan2sketch.freecad.document import create_body
from scan2sketch.freecad.pad_writer import create_pad
from scan2sketch.freecad.sketch_writer import create_scan_sketch


payload = json.loads((ROOT / "build/razor-current.json").read_text(encoding="utf-8"))
geometry = scan_geometry_from_dict(payload["geometry"])
geometry = regularize_geometry_for_cad(geometry)
session = CorrectionSession(geometry)
session.keep_all_original_proposals()
doc = App.newDocument("RazorDressupDiagnostic")
try:
    body = create_body(doc)
    sketch = create_scan_sketch(doc, body, session.geometry, "Razor")
    pad_result = create_pad(doc, body, sketch, 3.0, "Pad")
    assert pad_result.succeeded, pad_result.message
    shape = pad_result.pad.Shape
    rows = []
    candidates = [
        (index, edge) for index, edge in enumerate(shape.Edges, 1)
        if edge.BoundBox.ZLength < 1e-7 and edge.Length > 10
    ]
    for index, edge in candidates:
        attempts = {}
        for operation in ("makeFillet", "makeChamfer"):
            attempts[operation] = {}
            for size in (0.10, 0.50, 1.00):
                try:
                    dressed = getattr(shape, operation)(size, [edge])
                    attempts[operation][str(size)] = bool(dressed and dressed.isValid())
                except Exception:
                    attempts[operation][str(size)] = False
        rows.append({
            "edge": index,
            "length": edge.Length,
            "z_length": edge.BoundBox.ZLength,
            "attempts": attempts,
        })
    long_planar = [row for row in rows if row["z_length"] < 1e-7 and row["length"] > 10]
    partdesign = []
    for row in long_planar:
        values = {"edge": row["edge"]}
        for type_name in ("Fillet", "Chamfer"):
            feature = body.newObject(f"PartDesign::{type_name}", f"Probe{type_name}{row['edge']}")
            feature.Base = (pad_result.pad, [f"Edge{row['edge']}"])
            if type_name == "Fillet":
                feature.Radius = 1.0
            else:
                feature.Size = 1.0
            doc.recompute()
            values[type_name] = bool(not feature.Shape.isNull() and feature.Shape.isValid())
            doc.removeObject(feature.Name)
            body.Tip = pad_result.pad
            doc.recompute()
        partdesign.append(values)
    print(json.dumps({
        "shape_edges": len(shape.Edges),
        "long_planar_edges": long_planar,
        "partdesign_1mm": partdesign,
        "success_counts": {
            operation: {
                str(size): sum(row["attempts"][operation][str(size)] for row in rows)
                for size in (0.10, 0.50, 1.00)
            }
            for operation in ("makeFillet", "makeChamfer")
        },
    }, indent=2))
finally:
    App.closeDocument(doc.Name)
