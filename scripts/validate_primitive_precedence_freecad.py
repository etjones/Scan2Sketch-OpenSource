"""Regression: an explicit primitive choice must survive Sketch and Pad creation."""

from pathlib import Path
import json
import math
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import FreeCAD as App

from scan2sketch.core.correction_session import CorrectionSession
from scan2sketch.core.models import scan_geometry_from_dict
from scan2sketch.freecad.document import create_body
from scan2sketch.freecad.pad_writer import create_pad
from scan2sketch.freecad.sketch_writer import create_scan_sketch


def load_case(name):
    path = ROOT / "build" / "production-suite" / f"{name}-source-geometry.json"
    return scan_geometry_from_dict(json.loads(path.read_text(encoding="utf-8")))


def write_and_pad(name, geometry):
    document = App.newDocument(f"PrimitivePrecedence_{name}")
    try:
        body = create_body(document)
        sketch = create_scan_sketch(document, body, geometry, f"{name}_Sketch")
        document.recompute()
        pad = create_pad(document, body, sketch, 3.0, f"{name}_Pad")
        document.recompute()
        assert sketch.Shape.isValid()
        assert pad.succeeded, pad.message
        assert pad.pad.Shape.isValid()
        assert len(pad.pad.Shape.Solids) == 1
        shape = pad.pad.Shape
        top_edge_indices = [
            index for index, edge in enumerate(shape.Edges, 1)
            if edge.BoundBox.ZLength < 1e-7 and edge.CenterOfMass.z > 2.9
        ]
        vertical_edge_indices = [
            index for index, edge in enumerate(shape.Edges, 1)
            if edge.BoundBox.ZLength > 2.9
        ]
        top_edges = [shape.Edges[index - 1] for index in top_edge_indices]
        vertical_edges = [
            shape.Edges[index - 1] for index in vertical_edge_indices
        ]
        def successful(operation, edges):
            count = 0
            for edge in edges:
                try:
                    edited = getattr(shape, operation)(0.10, [edge])
                    count += int(
                        edited is not None and not edited.isNull()
                        and edited.isValid()
                    )
                except Exception:
                    pass
            return count
        def successful_partdesign(type_name, edge_indices):
            count = 0
            for sequence, edge_index in enumerate(edge_indices):
                feature = body.newObject(
                    f"PartDesign::{type_name}",
                    f"{type_name}_{sequence}",
                )
                feature.Base = (pad.pad, [f"Edge{edge_index}"])
                if type_name == "Fillet":
                    feature.Radius = 0.10
                else:
                    feature.Size = 0.10
                document.recompute()
                count += int(
                    not feature.Shape.isNull() and feature.Shape.isValid()
                )
                document.removeObject(feature.Name)
                body.Tip = pad.pad
                document.recompute()
            return count
        return {
            "geometry_count": sketch.GeometryCount,
            "top_edges": len(top_edges),
            "vertical_edges": len(vertical_edges),
            "top_fillets": successful("makeFillet", top_edges),
            "top_chamfers": successful("makeChamfer", top_edges),
            "vertical_fillets": successful("makeFillet", vertical_edges),
            "vertical_chamfers": successful("makeChamfer", vertical_edges),
            "partdesign_top_fillets": successful_partdesign(
                "Fillet", top_edge_indices
            ),
            "partdesign_top_chamfers": successful_partdesign(
                "Chamfer", top_edge_indices
            ),
            "partdesign_vertical_fillets": successful_partdesign(
                "Fillet", vertical_edge_indices
            ),
            "partdesign_vertical_chamfers": successful_partdesign(
                "Chamfer", vertical_edge_indices
            ),
        }
    finally:
        App.closeDocument(document.Name)


# Washer: review segments first, then explicitly choose the mathematical outer
# circle.  Both outer boundary and hole must be emitted as true Sketcher circles.
washer = CorrectionSession(load_case("washer"))
washer.start_segment_hybrid()
washer.apply_segment_hybrid()
outer_circle = next(
    item for item in washer.geometry.metadata["primitive_proposals"]
    if item.get("kind") == "outer_circle" and item.get("status") == "pending"
)
washer.accept_circle_proposal(outer_circle["id"])
assert "cad_segment_plans" not in washer.geometry.metadata
assert len(washer.geometry.outer_loops) == 0
assert sum(not circle.is_hole for circle in washer.geometry.circles) == 1
assert sum(circle.is_hole for circle in washer.geometry.circles) >= 1
washer_result = write_and_pad("washer", washer.geometry)
assert washer_result["geometry_count"] == len(washer.geometry.circles)
assert washer_result["top_fillets"] == washer_result["top_edges"]
assert washer_result["top_chamfers"] == washer_result["top_edges"]
assert washer_result["partdesign_top_fillets"] == washer_result["top_edges"]
assert washer_result["partdesign_top_chamfers"] == washer_result["top_edges"]

# Nut: a confirmed regular polygon must likewise supersede the older local
# segment plan rather than becoming curved or jagged during Sketch creation.
nut = CorrectionSession(load_case("nut"))
nut.start_segment_hybrid()
nut.apply_segment_hybrid()
polygon = next((
    item for item in nut.geometry.metadata["primitive_proposals"]
    if item.get("kind") == "outer_regular_polygon" and item.get("status") == "pending"
), None)
if polygon is None:
    # The checked-in production fixture predates regular-polygon proposals.
    # Add a deterministic six-sided proposal to exercise current precedence.
    points = nut.geometry.outer_loops[0].normalized_points()
    x_min, x_max = min(p.x_mm for p in points), max(p.x_mm for p in points)
    y_min, y_max = min(p.y_mm for p in points), max(p.y_mm for p in points)
    center_x, center_y = (x_min + x_max) / 2, (y_min + y_max) / 2
    radius = min(x_max - x_min, y_max - y_min) / 2
    vertices = [
        {
            "x_mm": center_x + radius * math.cos(math.radians(30 + 60 * index)),
            "y_mm": center_y + radius * math.sin(math.radians(30 + 60 * index)),
        }
        for index in range(6)
    ]
    polygon = {
        "id": "regression-nut-hexagon",
        "kind": "outer_regular_polygon",
        "status": "pending",
        "target_loop_index": 0,
        "polygon": {
            "sides": 6,
            "vertices": vertices,
            "center": {"x_mm": center_x, "y_mm": center_y},
            "across_flats_mm": radius * math.sqrt(3),
        },
    }
    geometry_with_polygon = nut.geometry
    geometry_with_polygon.metadata["primitive_proposals"].append(polygon)
    nut = CorrectionSession(geometry_with_polygon)
nut.accept_primitive_proposal(polygon["id"])
assert "cad_segment_plans" not in nut.geometry.metadata
nut_points = nut.geometry.outer_loops[0].normalized_points()
assert len(nut_points) == int(polygon["polygon"]["sides"])
nut_result = write_and_pad("nut", nut.geometry)
assert nut_result["geometry_count"] >= len(nut_points)
assert nut_result["vertical_fillets"] >= len(nut_points)
assert nut_result["vertical_chamfers"] >= len(nut_points)
assert nut_result["partdesign_vertical_fillets"] >= len(nut_points)
assert nut_result["partdesign_vertical_chamfers"] >= len(nut_points)

print(json.dumps({
    "success": True,
    "washer_true_circles": len(washer.geometry.circles),
    "washer": washer_result,
    "nut_polygon_sides": len(nut_points),
    "nut": nut_result,
}))
