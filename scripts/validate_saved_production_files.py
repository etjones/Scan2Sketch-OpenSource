"""Reopen every production FCStd and verify persisted Sketch/Pad shapes."""

from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import FreeCAD as App


directory = ROOT / "build" / "production-suite"
items = []
for path in sorted(directory.glob("*.FCStd")):
    document = App.openDocument(str(path))
    try:
        document.recompute()
        sketches = [obj for obj in document.Objects if obj.TypeId == "Sketcher::SketchObject"]
        pads = [obj for obj in document.Objects if obj.TypeId == "PartDesign::Pad"]
        assert len(sketches) == 1, (path, len(sketches))
        assert len(pads) == 1, (path, len(pads))
        assert sketches[0].Shape.isValid(), path
        assert pads[0].Shape.isValid(), path
        assert len(pads[0].Shape.Solids) == 1, path
        items.append(
            {
                "file": path.name,
                "sketch_geometries": sketches[0].GeometryCount,
                "geometry_types": [
                    geometry.__class__.__name__ for geometry in sketches[0].Geometry
                ],
                "sketch_valid": True,
                "pad_valid": True,
                "solid_count": 1,
            }
        )
    finally:
        App.closeDocument(document.Name)

assert len(items) == 8, len(items)
report = {"success": True, "reopened_files": items}
(directory / "reopen-summary.json").write_text(
    json.dumps(report, indent=2), encoding="utf-8"
)
print(json.dumps(report, indent=2))
