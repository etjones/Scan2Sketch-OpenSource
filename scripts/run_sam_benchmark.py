"""Run official SAM ViT-B on the four real benchmark scans."""

from __future__ import annotations

import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scan2sketch.core.backends import AnalysisSettings
from scan2sketch.core.calibration import Calibration
from scan2sketch.core.correction_session import CorrectionSession
from scan2sketch.core.sam_backend import SAMBackend


CASES = [
    ("nut", Path.home() / "Downloads" / "Scan_20260713 (2).png", [83, 652, 107, 107], [(96, 705)], [(135, 711)]),
    ("washer", Path.home() / "Downloads" / "Scan_20260714 (2).png", [499, 768, 417, 421], [(697, 870), (697, 1080), (590, 976), (805, 976)], [(697, 976)]),
    ("square", Path.home() / "Downloads" / "Scan_20260714 (3).png", [627, 1575, 404, 437], [], []),
    ("wrench", Path.home() / "Downloads" / "Scan_20260714 (4).png", [832, 913, 460, 1705], [], []),
]

output = ROOT / "build" / "sam-benchmark"
output.mkdir(parents=True, exist_ok=True)
backend = SAMBackend(ROOT / "build" / "models" / "sam_vit_b_01ec64.pth")
calibration = Calibration.from_dpi(300.0)
summary = {
    "backend": backend.name,
    "device": "cpu",
    "model_load_seconds": backend.model_load_seconds,
    "cases": [],
}
case_filter = os.environ.get("SCAN2SKETCH_CASE")
selected_cases = [case for case in CASES if not case_filter or case[0] == case_filter]
for name, image_path, bbox, positive_points, negative_points in selected_cases:
    result, mask = backend.analyze_box(
        image_path,
        calibration,
        bbox,
        AnalysisSettings(simplify_tolerance_mm=0.20),
        positive_points_px=positive_points,
        negative_points_px=negative_points,
    )
    case_dir = output / name
    case_dir.mkdir(parents=True, exist_ok=True)
    backend.cv2.imwrite(str(case_dir / "mask.png"), mask)
    backend.render_overlay(image_path, result, case_dir / "overlay.png")
    geometry_path = case_dir / "geometry.json"
    geometry_path.write_text(result.geometry.to_json(), encoding="utf-8")
    proposals = result.geometry.metadata.get("primitive_proposals", [])
    accepted_geometry = None
    if proposals:
        session = CorrectionSession(result.geometry)
        for proposal in proposals:
            if proposal.get("status") == "pending":
                session.accept_circle_proposal(proposal["id"])
        accepted_geometry = session.geometry
        (case_dir / "geometry_accepted.json").write_text(
            accepted_geometry.to_json(), encoding="utf-8"
        )
    case = {
        "name": name,
        "image_path": str(image_path),
        "diagnostics": result.diagnostics,
        "outer_points": [len(loop.points) for loop in result.geometry.outer_loops],
        "inner_points": [len(loop.points) for loop in result.geometry.inner_loops],
        "circle_count": len(result.geometry.circles),
        "proposal_count": len(proposals),
        "accepted_circle_count": (
            len(accepted_geometry.circles) if accepted_geometry is not None else None
        ),
    }
    summary["cases"].append(case)
    print(
        name,
        f"IoU={result.diagnostics['selected_predicted_iou']:.4f}",
        f"time={result.diagnostics['inference_seconds']:.2f}s",
        f"outer={case['outer_points']}",
        f"inner={case['inner_points']}",
        f"circles={case['circle_count']}",
        f"valid={result.diagnostics['validation']['valid']}",
        flush=True,
    )
(output / "summary.json").write_text(
    json.dumps(summary, indent=2), encoding="utf-8"
)
print(f"Bericht: {output / 'summary.json'}")
