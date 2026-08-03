"""Validate a mixed line/spline segment hybrid as a real FreeCAD pad."""

from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import FreeCAD as App

from scan2sketch.core.models import scan_geometry_from_dict
from scan2sketch.core.segment_hybrid import (
    apply_segment_hybrid_plan,
    build_segment_hybrid_plan,
    select_segment_candidate,
)
from scan2sketch.core.validation import validate_scan_geometry
from scan2sketch.freecad.document import create_body
from scan2sketch.freecad.pad_writer import create_pad
from scan2sketch.freecad.sketch_writer import create_scan_sketch


source = ROOT / "build" / "real-1200-baseline" / "wrench_geometry.json"
output = ROOT / "build" / "segment-hybrid"
output.mkdir(parents=True, exist_ok=True)
geometry = scan_geometry_from_dict(json.loads(source.read_text(encoding="utf-8")))
plan = build_segment_hybrid_plan(geometry.outer_loops[0])
selection = []
for section in plan["sections"]:
    by_kind = {item["kind"]: item for item in section["candidates"]}
    candidate = by_kind.get("line") or by_kind.get("spline") or by_kind["source"]
    plan = select_segment_candidate(plan, section["id"], candidate["id"])
    selection.append({"section": section["id"], "kind": candidate["kind"]})

hybrid, diagnostics = apply_segment_hybrid_plan(geometry, plan)
report = validate_scan_geometry(hybrid)
assert report.valid, [(issue.code, issue.message) for issue in report.issues]

document = App.newDocument("Scan2Sketch_Wrench_SegmentHybrid")
try:
    body = create_body(document)
    sketch = create_scan_sketch(document, body, hybrid, "WrenchHybridSketch")
    document.recompute()
    assert sketch.Shape.isValid()
    pad = create_pad(document, body, sketch, 3.0, "WrenchHybridPad")
    document.recompute()
    assert pad.succeeded, pad.message
    assert pad.pad.Shape.isValid()
    assert len(pad.pad.Shape.Solids) == 1
    target = output / "wrench-segment-hybrid.FCStd"
    document.saveAs(str(target))
    result = {
        "sections": len(plan["sections"]),
        "selection": selection,
        "result_points": len(hybrid.outer_loops[0].normalized_points()),
        "sketch_geometries": sketch.GeometryCount,
        "sketch_valid": sketch.Shape.isValid(),
        "pad_valid": pad.pad.Shape.isValid(),
        "solid_count": len(pad.pad.Shape.Solids),
        "saved": target.is_file(),
        "provenance": diagnostics["provenance"],
    }
    (output / "wrench-segment-hybrid.json").write_text(
        json.dumps(result, indent=2), encoding="utf-8"
    )
    print(json.dumps(result))
finally:
    App.closeDocument(document.Name)
