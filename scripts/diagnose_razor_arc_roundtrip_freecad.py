from pathlib import Path
import json
import math
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import FreeCAD as App
import Part

from scan2sketch.core.cad_regularization import regularize_geometry_for_cad
from scan2sketch.core.contour_vectorization import vectorize_geometry_for_sketch
from scan2sketch.core.models import scan_geometry_from_dict, ArcSegmentMM
from scan2sketch.freecad.document import create_body
from scan2sketch.freecad.sketch_writer import create_scan_sketch

payload = json.loads((ROOT / "build/razor-current.json").read_text(encoding="utf-8"))
geometry = regularize_geometry_for_cad(scan_geometry_from_dict(payload["geometry"]))
vectorized = vectorize_geometry_for_sketch(geometry)
document = App.newDocument("RazorArcRoundtripDiagnostic")
try:
    sketch = create_scan_sketch(document, create_body(document), geometry, "Razor")
    rows = []
    sketch_index = len(vectorized.outer_loops) and sum(len(loop.normalized_points()) for loop in vectorized.outer_loops) or 0
    for loop in vectorized.segment_loops:
        for segment in loop.segments:
            item = sketch.Geometry[sketch_index]
            if isinstance(segment, ArcSegmentMM):
                raw = Part.Arc(App.Vector(segment.start.x_mm, segment.start.y_mm, 0),
                               App.Vector(segment.midpoint.x_mm, segment.midpoint.y_mm, 0),
                               App.Vector(segment.end.x_mm, segment.end.y_mm, 0))
                parameters = [float(item.FirstParameter) +
                              (float(item.LastParameter) - float(item.FirstParameter)) * step / 2000
                              for step in range(2001)]
                samples = [item.value(value) for value in parameters]
                actual = min(samples, key=lambda point: math.hypot(
                    point.x - segment.midpoint.x_mm, point.y - segment.midpoint.y_mm))
                error = math.hypot(actual.x - segment.midpoint.x_mm,
                                   actual.y - segment.midpoint.y_mm)
                rows.append({
                    "index": sketch_index,
                    "intended": [segment.midpoint.x_mm, segment.midpoint.y_mm],
                    "actual": [actual.x, actual.y],
                    "midpoint_error_mm": error,
                    "first_parameter": float(item.FirstParameter),
                    "last_parameter": float(item.LastParameter),
                    "raw_start_error": math.hypot(raw.StartPoint.x - segment.start.x_mm,
                                                  raw.StartPoint.y - segment.start.y_mm),
                    "raw_end_error": math.hypot(raw.EndPoint.x - segment.end.x_mm,
                                                raw.EndPoint.y - segment.end.y_mm),
                })
            sketch_index += 1
    print(json.dumps(rows, indent=2))
finally:
    App.closeDocument(document.Name)
