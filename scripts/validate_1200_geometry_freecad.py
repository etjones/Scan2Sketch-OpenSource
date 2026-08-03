"""Validate precomputed 1200 dpi contours as real Sketches and Pads."""

from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import FreeCAD as App

from scan2sketch.core.models import scan_geometry_from_dict
from scan2sketch.core.validation import validate_scan_geometry
from scan2sketch.freecad.document import create_body
from scan2sketch.freecad.sketch_writer import create_scan_sketch
from scan2sketch.freecad.pad_writer import create_pad


source = ROOT / "build" / "real-1200-baseline"
output = ROOT / "build" / "real-1200-freecad"
output.mkdir(parents=True, exist_ok=True)
summary = {"dpi": 1200, "freecad_version": ".".join(App.Version()[:3]), "cases": []}
for path in sorted(source.glob("*_geometry.json")):
    geometry = scan_geometry_from_dict(json.loads(path.read_text(encoding="utf-8")))
    validation = validate_scan_geometry(geometry)
    assert validation.valid, [(issue.code, issue.message) for issue in validation.issues]
    name = path.stem.replace("_geometry", "")
    document = App.newDocument("S2S1200_" + name)
    try:
        body = create_body(document)
        sketch = create_scan_sketch(document, body, geometry, name + "_Sketch")
        document.recompute()
        pad = create_pad(document, body, sketch, 3.0, name + "_Pad")
        document.recompute()
        assert sketch.Shape.isValid()
        assert pad.succeeded and pad.pad.Shape.isValid()
        saved = output / f"{name}.FCStd"
        document.saveAs(str(saved))
        summary["cases"].append({
            "name": name,
            "sketch_geometries": sketch.GeometryCount,
            "sketch_valid": sketch.Shape.isValid(),
            "pad_valid": pad.pad.Shape.isValid(),
            "solid_count": len(pad.pad.Shape.Solids),
        })
    finally:
        App.closeDocument(document.Name)

(output / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
print(json.dumps(summary))
