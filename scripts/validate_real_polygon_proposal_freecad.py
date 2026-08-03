"""Accept the real nut hexagon proposal and validate its FreeCAD pad."""

from pathlib import Path
import json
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


payload = json.loads(
    (
        ROOT / "build" / "roi-production" / "nut-lines-geometry.json"
    ).read_text(encoding="utf-8")
)
geometry = scan_geometry_from_dict(payload)
proposal = next(
    item
    for item in geometry.metadata["primitive_proposals"]
    if item["kind"] == "outer_regular_polygon"
)
session = CorrectionSession(geometry)
validation = session.accept_primitive_proposal(proposal["id"])
assert validation.valid
assert len(session.geometry.outer_loops[0].normalized_points()) == 6

document = App.newDocument("RealNutPolygonProposal")
try:
    body = create_body(document)
    sketch = create_scan_sketch(
        document, body, session.geometry, "RealNutHexagonSketch"
    )
    document.recompute()
    pad = create_pad(
        document, body, sketch, 4.0, "RealNutHexagonPad"
    )
    document.recompute()
    assert sketch.Shape.isValid()
    assert pad.succeeded and pad.pad.Shape.isValid()
    assert len(pad.pad.Shape.Solids) == 1
    print(json.dumps({
        "success": True,
        "sides": proposal["polygon"]["sides"],
        "across_flats_mm": proposal["polygon"]["across_flats_mm"],
        "rms_residual_mm": proposal["polygon"]["rms_residual_mm"],
        "max_residual_mm": proposal["polygon"]["max_residual_mm"],
        "geometry_count": sketch.GeometryCount,
        "pad_valid": True,
        "solid_count": 1,
    }))
finally:
    App.closeDocument(document.Name)
