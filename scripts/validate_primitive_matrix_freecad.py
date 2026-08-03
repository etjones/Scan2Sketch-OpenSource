"""Deterministic primitive-recognition matrix through real FreeCAD geometry."""

from pathlib import Path
import json
import math
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import FreeCAD as App

from scan2sketch.core.models import CircleMM, ContourLoop, PointMM, ScanGeometry
from scan2sketch.core.offset import offset_scan_geometry
from scan2sketch.core.primitive_fitting import fit_circle_candidate, fit_regular_polygon
from scan2sketch.core.validation import validate_scan_geometry
from scan2sketch.freecad.document import create_body
from scan2sketch.freecad.pad_writer import create_pad
from scan2sketch.freecad.sketch_writer import create_scan_sketch


def polygon_samples(sides, radius=12.0, samples_per_edge=18):
    vertices = [
        PointMM(
            radius * math.cos(0.19 + index * 2 * math.pi / sides),
            radius * math.sin(0.19 + index * 2 * math.pi / sides),
        )
        for index in range(sides)
    ]
    samples = []
    for edge, (start, end) in enumerate(zip(vertices, vertices[1:] + vertices[:1])):
        dx, dy = end.x_mm - start.x_mm, end.y_mm - start.y_mm
        length = math.hypot(dx, dy)
        nx, ny = -dy / length, dx / length
        for index in range(samples_per_edge):
            fraction = index / samples_per_edge
            noise = 0.009 * math.sin((edge * samples_per_edge + index) * 1.71)
            samples.append(PointMM(
                start.x_mm + fraction * dx + noise * nx,
                start.y_mm + fraction * dy + noise * ny,
            ))
    return samples


def circle_samples(radius=9.0, count=144):
    return [
        PointMM(
            2.0 + (radius + 0.008 * math.sin(index * 2.13)) * math.cos(index * 2 * math.pi / count),
            -1.5 + (radius + 0.008 * math.sin(index * 2.13)) * math.sin(index * 2 * math.pi / count),
        )
        for index in range(count)
    ]


def check_freecad(name, geometry):
    report = validate_scan_geometry(geometry)
    assert report.valid, [(issue.code, issue.message) for issue in report.issues]
    document = App.newDocument(name)
    try:
        body = create_body(document)
        sketch = create_scan_sketch(document, body, geometry, name + "_Sketch")
        document.recompute()
        assert sketch.Shape.isValid()
        pad = create_pad(document, body, sketch, 2.5, name + "_Pad")
        document.recompute()
        assert pad.succeeded and pad.pad.Shape.isValid()
        assert len(pad.pad.Shape.Solids) == 1
        return sketch.GeometryCount
    finally:
        App.closeDocument(document.Name)


results = []
for sides in (3, 4, 6, 8):
    fit = fit_regular_polygon(polygon_samples(sides), sides)
    assert fit.rms_residual_mm < 0.015
    assert fit.max_residual_mm < 0.025
    geometry = ScanGeometry(0.02, [ContourLoop(fit.vertices)])
    offset = offset_scan_geometry(geometry, 0.20)
    entry = {
        "shape": f"regular-{sides}-gon",
        "rms_mm": fit.rms_residual_mm,
        "max_mm": fit.max_residual_mm,
        "geometry_count": check_freecad(f"Primitive_{sides}", geometry),
        "offset_geometry_count": check_freecad(f"Primitive_{sides}_Offset", offset),
        "offset_backend": offset.metadata["xy_offset_backend"],
    }
    assert entry["geometry_count"] == sides
    results.append(entry)

circle = fit_circle_candidate(circle_samples(), is_hole=False)
assert circle.rms_residual_mm < 0.010
circle_geometry = ScanGeometry(
    0.02,
    [],
    circles=[
        circle,
        CircleMM(circle.center, 3.0, is_hole=True),
    ],
)
results.append({
    "shape": "circle-with-circular-hole",
    "radius_mm": circle.radius_mm,
    "rms_mm": circle.rms_residual_mm,
    "max_mm": circle.max_residual_mm,
    "geometry_count": check_freecad("Primitive_Circle_Hole", circle_geometry),
})

output = ROOT / "build" / "primitive-matrix"
output.mkdir(parents=True, exist_ok=True)
(output / "report.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
print(json.dumps({"success": True, "cases": results}))
