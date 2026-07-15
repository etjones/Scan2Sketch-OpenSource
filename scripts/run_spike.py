"""Generate a calibrated hexagon image, extract it, and optionally validate in FreeCAD."""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import sys

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scan2sketch.core.calibration import Calibration
from scan2sketch.core.spike_backend import extract_largest_convex_outer_contour


def make_hexagon(path: Path, width_mm: float = 13.0, mm_per_pixel: float = 0.02) -> None:
    canvas_mm = 20.0
    size = round(canvas_mm / mm_per_pixel)
    cx = cy = size / 2
    radius_px = width_mm / (math.sqrt(3) * mm_per_pixel)
    points = [(cx + radius_px * math.cos(math.radians(30 + 60 * i)), cy + radius_px * math.sin(math.radians(30 + 60 * i))) for i in range(6)]
    image = Image.new("L", (size, size), 255)
    ImageDraw.Draw(image).polygon(points, fill=0)
    image.save(path, dpi=(25.4 / mm_per_pixel, 25.4 / mm_per_pixel))


def bounds_width(points) -> float:
    return max(p.x_mm for p in points) - min(p.x_mm for p in points)


def freecad_validate(loop, pad_height_mm: float) -> dict[str, object]:
    try:
        import FreeCAD as App
        import Part
    except ImportError:
        return {"executed": False, "reason": "Run with FreeCADCmd for CAD validation."}
    from scan2sketch.freecad.sketch_writer import create_polygon_sketch
    doc = App.newDocument("Scan2SketchSpike")
    body = doc.addObject("PartDesign::Body", "Body")
    sketch = create_polygon_sketch(doc, body, loop)
    points = loop.normalized_points()
    wire = Part.makePolygon([App.Vector(p.x_mm, p.y_mm, 0) for p in points] + [App.Vector(points[0].x_mm, points[0].y_mm, 0)])
    face = Part.Face(wire)
    solid = face.extrude(App.Vector(0, 0, pad_height_mm))
    result = {
        "executed": True,
        "sketch_geometry_count": sketch.GeometryCount,
        "wire_closed": wire.isClosed(),
        "face_valid": face.isValid(),
        "face_area_mm2": face.Area,
        "pad_test_height_mm": pad_height_mm,
        "extruded_solid_valid": solid.isValid(),
        "extruded_solid_count": len(solid.Solids),
    }
    App.closeDocument(doc.Name)
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, default=ROOT / "build" / "spike")
    parser.add_argument("--pad-height-mm", type=float, default=6.5)
    # FreeCADCmd adds its own arguments; ignore only those unknown to this script.
    args, _unknown = parser.parse_known_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    image_path = args.output_dir / "hexagon_13mm.png"
    make_hexagon(image_path)
    geometry = extract_largest_convex_outer_contour(image_path, Calibration(0.02, "synthetic"))
    loop = geometry.outer_loops[0]
    measured_width = bounds_width(loop.points)
    report = {
        "input": str(image_path),
        "expected_width_mm": 13.0,
        "measured_width_mm": measured_width,
        "absolute_width_error_mm": abs(measured_width - 13.0),
        "geometry_elements": len(loop.points),
        "neutral_geometry": json.loads(geometry.to_json()),
        "freecad": freecad_validate(loop, args.pad_height_mm),
    }
    report_path = args.output_dir / "spike_report.json"
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
