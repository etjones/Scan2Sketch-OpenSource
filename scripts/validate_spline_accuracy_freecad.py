"""Measure final wrench line/B-spline profile against its source polygon."""

from pathlib import Path
import json
import math
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import FreeCAD as App
import Part


source_data = json.loads(
    (ROOT / "build" / "production-suite" / "wrench-source-geometry.json").read_text(
        encoding="utf-8"
    )
)
source_points = source_data["outer_loops"][0]["points"]
source_vectors = [
    App.Vector(point["x_mm"], point["y_mm"], 0) for point in source_points
]
source_wire = Part.makePolygon(source_vectors + source_vectors[:1])

document = App.openDocument(
    str(ROOT / "build" / "production-suite" / "wrench-original.FCStd")
)
try:
    sketch = next(obj for obj in document.Objects if obj.TypeId == "Sketcher::SketchObject")
    edges = [geometry.toShape() for geometry in sketch.Geometry]
    target_compound = Part.makeCompound(edges)
    source_to_target = [
        Part.Vertex(vector).distToShape(target_compound)[0] for vector in source_vectors
    ]
    target_to_source = []
    per_geometry_maximum = []
    for edge in edges:
        edge_distances = []
        for vector in edge.discretize(Deflection=0.03):
            distance = Part.Vertex(vector).distToShape(source_wire)[0]
            target_to_source.append(distance)
            edge_distances.append(distance)
        per_geometry_maximum.append(max(edge_distances))
    distances = source_to_target + target_to_source
    report = {
        "source_points": len(source_points),
        "sketch_geometries": sketch.GeometryCount,
        "geometry_types": [item.__class__.__name__ for item in sketch.Geometry],
        "rms_deviation_mm": math.sqrt(sum(value * value for value in distances) / len(distances)),
        "p95_deviation_mm": sorted(distances)[round((len(distances) - 1) * 0.95)],
        "maximum_deviation_mm": max(distances),
        "sample_count": len(distances),
        "per_geometry_maximum_mm": per_geometry_maximum,
    }
    assert report["rms_deviation_mm"] <= 0.20, report
    assert report["maximum_deviation_mm"] <= 0.55, report
    target = ROOT / "build" / "production-suite" / "wrench-spline-accuracy.json"
    target.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
finally:
    App.closeDocument(document.Name)
