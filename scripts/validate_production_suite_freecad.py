"""Full real-scan production run inside FreeCAD 1.1.1."""

from pathlib import Path
import json
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import FreeCAD as App

from scan2sketch.core.backends import AnalysisSettings
from scan2sketch.core.calibration import Calibration
from scan2sketch.core.correction_session import CorrectionSession
from scan2sketch.core.external_backend import ExternalOpenCVBackend
from scan2sketch.core.models import scan_geometry_from_dict
from scan2sketch.core.offset import offset_scan_geometry
from scan2sketch.core.validation import validate_scan_geometry
from scan2sketch.freecad.document import create_body
from scan2sketch.freecad.pad_writer import create_pad
from scan2sketch.freecad.sketch_writer import create_scan_sketch


CASES = [
    ("nut", Path.home() / "Downloads" / "Scan_20260713 (2).png", (96, 705)),
    ("washer", Path.home() / "Downloads" / "Scan_20260714 (2).png", (590, 976)),
    ("square", Path.home() / "Downloads" / "Scan_20260714 (3).png", (820, 1780)),
    ("wrench", Path.home() / "Downloads" / "Scan_20260714 (4).png", (1040, 1700)),
]


def clone_geometry(geometry):
    return scan_geometry_from_dict(json.loads(geometry.to_json()))


def accept_pending_outer_circle(geometry):
    pending = [
        item
        for item in geometry.metadata.get("primitive_proposals", [])
        if (
            item.get("kind") == "outer_circle"
            and item.get("status") == "pending"
            # Ambiguous radial bands require a real user choice and must never
            # be silently accepted by an integration test.
            and not item.get("ambiguity_group")
        )
    ]
    if not pending:
        return geometry, False
    session = CorrectionSession(geometry)
    session.accept_circle_proposal(pending[0]["id"])
    assert session.validate().valid
    assert session.undo()
    assert session.redo()
    return session.geometry, True


def create_and_check(name, geometry, pad_height, save_path):
    report = validate_scan_geometry(geometry)
    assert report.valid, [(issue.code, issue.message) for issue in report.issues]
    document = App.newDocument(name)
    try:
        body = create_body(document)
        sketch = create_scan_sketch(document, body, geometry, f"{name}_Sketch")
        document.recompute()
        assert sketch.Shape.isValid()
        pad = create_pad(document, body, sketch, pad_height, f"{name}_Pad")
        document.recompute()
        assert pad.succeeded, pad.message
        assert pad.pad is not None and pad.pad.Shape.isValid()
        assert len(pad.pad.Shape.Solids) == 1
        document.saveAs(str(save_path))
        return {
            "sketch_geometries": sketch.GeometryCount,
            "sketch_valid": sketch.Shape.isValid(),
            "pad_valid": pad.pad.Shape.isValid(),
            "solid_count": len(pad.pad.Shape.Solids),
            "saved": save_path.is_file(),
        }
    finally:
        App.closeDocument(document.Name)


output = ROOT / "build" / "production-suite"
output.mkdir(parents=True, exist_ok=True)
backend = ExternalOpenCVBackend(ROOT)
runtime = backend.validate_runtime()
assert runtime["analysis_mode"] == "triple-hybrid-opencv-sam-hq"
calibration = Calibration.from_dpi(300.0)
suite = {
    "freecad_version": ".".join(App.Version()[:3]),
    "runtime": runtime,
    "cases": [],
}
for case_name, image_path, selection_point in CASES:
    started = time.perf_counter()
    analysis = backend.analyze(
        image_path,
        calibration,
        AnalysisSettings(simplify_tolerance_mm=0.20),
        selection_point_px=selection_point,
    )
    (output / f"{case_name}-source-geometry.json").write_text(
        analysis.geometry.to_json(), encoding="utf-8"
    )
    assert analysis.diagnostics["backend"] == "experimental-opencv-sam-hq-fusion"
    source = clone_geometry(analysis.geometry)
    source, circle_accepted = accept_pending_outer_circle(source)
    original = create_and_check(
        f"Production_{case_name}_Original",
        source,
        3.0,
        output / f"{case_name}-original.FCStd",
    )

    negative_source = clone_geometry(analysis.geometry)
    negative_source.inner_loops = []
    negative_source.circles = [
        circle for circle in negative_source.circles if not circle.is_hole
    ]
    negative_source, negative_circle_accepted = accept_pending_outer_circle(
        negative_source
    )
    source_points = (
        negative_source.outer_loops[0].normalized_points()
        if negative_source.outer_loops
        else []
    )
    source_width = (
        max(point.x_mm for point in source_points)
        - min(point.x_mm for point in source_points)
        if source_points
        else next(
            circle.radius_mm * 2
            for circle in negative_source.circles
            if not circle.is_hole
        )
    )
    negative_geometry = offset_scan_geometry(negative_source, 0.20)
    target_points = (
        negative_geometry.outer_loops[0].normalized_points()
        if negative_geometry.outer_loops
        else []
    )
    target_width = (
        max(point.x_mm for point in target_points)
        - min(point.x_mm for point in target_points)
        if target_points
        else next(
            circle.radius_mm * 2
            for circle in negative_geometry.circles
            if not circle.is_hole
        )
    )
    assert abs((target_width - source_width) - 0.40) <= 0.03
    negative = create_and_check(
        f"Production_{case_name}_Negative",
        negative_geometry,
        4.0,
        output / f"{case_name}-negative.FCStd",
    )
    item = {
        "name": case_name,
        "seconds": time.perf_counter() - started,
        "predicted_iou": max(
            details.get("selected_predicted_iou", 0.0)
            for details in analysis.diagnostics.get("source_diagnostics", {}).values()
        ),
        "fusion_winner": analysis.diagnostics.get("fusion", {}).get("winner"),
        "outer_points": [len(loop.points) for loop in analysis.geometry.outer_loops],
        "hole_circles": sum(circle.is_hole for circle in analysis.geometry.circles),
        "outer_circle_accepted": circle_accepted,
        "negative_outer_circle_accepted": negative_circle_accepted,
        "negative_width_growth_mm": target_width - source_width,
        "original": original,
        "negative": negative,
    }
    suite["cases"].append(item)
    print(json.dumps(item, ensure_ascii=False), flush=True)

(output / "summary.json").write_text(
    json.dumps(suite, indent=2, ensure_ascii=False), encoding="utf-8"
)
print(json.dumps({"success": True, "cases": len(suite["cases"])}, ensure_ascii=False))
