"""Prove line/arc/B-spline neutral segments translate to Sketcher geometry."""

from pathlib import Path
import json
import math
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import FreeCAD as App
import Part

from scan2sketch.core.models import (
    ArcSegmentMM,
    BSplineSegmentMM,
    LineSegmentMM,
    PointMM,
    ScanGeometry,
    SegmentLoop,
)
from scan2sketch.freecad.sketch_writer import create_scan_sketch


document = App.newDocument("Scan2SketchSegmentTranslation")

capsule_body = document.addObject("PartDesign::Body", "CapsuleBody")
capsule_geometry = ScanGeometry(
    mm_per_pixel=0.1,
    outer_loops=[],
    segment_loops=[
        SegmentLoop(
            segments=[
                LineSegmentMM(PointMM(0, 0), PointMM(10, 0)),
                ArcSegmentMM(PointMM(10, 0), PointMM(15, 5), PointMM(10, 10)),
                LineSegmentMM(PointMM(10, 10), PointMM(0, 10)),
                ArcSegmentMM(PointMM(0, 10), PointMM(-5, 5), PointMM(0, 0)),
            ]
        )
    ],
)
capsule_sketch = create_scan_sketch(
    document, capsule_body, capsule_geometry, "CapsuleSketch"
)

organic_body = document.addObject("PartDesign::Body", "OrganicBody")
organic_points = (
    PointMM(25, 0),
    PointMM(31, 1),
    PointMM(34, 6),
    PointMM(30, 11),
    PointMM(24, 9),
    PointMM(21, 4),
)
organic_geometry = ScanGeometry(
    mm_per_pixel=0.1,
    outer_loops=[],
    segment_loops=[
        SegmentLoop(segments=[BSplineSegmentMM(organic_points, periodic=True)])
    ],
)
organic_sketch = create_scan_sketch(
    document, organic_body, organic_geometry, "OrganicSketch"
)

smooth_body = document.addObject("PartDesign::Body", "SmoothBody")
smooth_geometry = ScanGeometry(
    mm_per_pixel=0.1,
    outer_loops=[],
    segment_loops=[SegmentLoop(segments=[
        LineSegmentMM(PointMM(0, 20), PointMM(20, 20)),
        BSplineSegmentMM(
            (PointMM(20, 20), PointMM(24, 22), PointMM(25, 25),
             PointMM(24, 28), PointMM(20, 30)),
            initial_tangent=PointMM(1, 0), final_tangent=PointMM(-1, 0),
        ),
        LineSegmentMM(PointMM(20, 30), PointMM(0, 30)),
        BSplineSegmentMM(
            (PointMM(0, 30), PointMM(-4, 28), PointMM(-5, 25),
             PointMM(-4, 22), PointMM(0, 20)),
            initial_tangent=PointMM(-1, 0), final_tangent=PointMM(1, 0),
        ),
    ])],
)
smooth_sketch = create_scan_sketch(
    document, smooth_body, smooth_geometry, "SmoothJunctionSketch"
)
document.recompute()

capsule_edges = [geometry.toShape() for geometry in capsule_sketch.Geometry]
capsule_wire = Part.Wire(capsule_edges)
capsule_face = Part.Face(capsule_wire)
organic_edge = organic_sketch.Geometry[0].toShape()
organic_wire = Part.Wire([organic_edge])
organic_face = Part.Face(organic_wire)
smooth_edges = [geometry.toShape() for geometry in smooth_sketch.Geometry]
smooth_wire = Part.Wire(smooth_edges)
smooth_face = Part.Face(smooth_wire)

def tangent_angle(first, second):
    left = first.tangentAt(first.LastParameter)
    right = second.tangentAt(second.FirstParameter)
    cosine = max(-1.0, min(1.0, left.dot(right) / (left.Length * right.Length)))
    return math.degrees(math.acos(cosine))

smooth_angles = [
    tangent_angle(edge, smooth_edges[(index + 1) % len(smooth_edges)])
    for index, edge in enumerate(smooth_edges)
]

report = {
    "capsule_geometry_count": capsule_sketch.GeometryCount,
    "capsule_wire_closed": capsule_wire.isClosed(),
    "capsule_face_valid": capsule_face.isValid(),
    "capsule_geometry_types": [item.__class__.__name__ for item in capsule_sketch.Geometry],
    "organic_geometry_count": organic_sketch.GeometryCount,
    "organic_wire_closed": organic_wire.isClosed(),
    "organic_face_valid": organic_face.isValid(),
    "organic_geometry_type": organic_sketch.Geometry[0].__class__.__name__,
    "organic_continuity": organic_sketch.Geometry[0].Continuity,
    "smooth_wire_closed": smooth_wire.isClosed(),
    "smooth_face_valid": smooth_face.isValid(),
    "smooth_junction_angles_deg": smooth_angles,
    "smooth_maximum_junction_angle_deg": max(smooth_angles),
}
print(json.dumps(report, indent=2))
if not all(
    [
        report["capsule_wire_closed"],
        report["capsule_face_valid"],
        report["organic_wire_closed"],
        report["organic_face_valid"],
        report["organic_continuity"] == "C2",
        report["smooth_wire_closed"],
        report["smooth_face_valid"],
        report["smooth_maximum_junction_angle_deg"] <= 0.01,
    ]
):
    raise RuntimeError("Mindestens eine übersetzte Segmentkontur ist ungültig.")
App.closeDocument(document.Name)
