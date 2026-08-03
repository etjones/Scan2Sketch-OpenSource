"""Verify the final nut contour proposals in the installed FreeCAD runtime."""

from pathlib import Path
from types import SimpleNamespace
import json
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scan2sketch.core.external_backend import ExternalOpenCVBackend
from scan2sketch.workflow import analyze_start_options


image_path = Path.home() / "Downloads" / "mutter1200dpi.png"
options = SimpleNamespace(
    image_path=image_path,
    secondary_image_path=None,
    dpi=1200.0,
    dpi_source="image-metadata",
    dpi_warning_code=None,
    mode="original",
    inner_contours="include",
    xy_allowance_mm=0.0,
    create_pad=False,
    pad_height_mm=4.0,
    theme_mode="dark",
    use_scanner_calibration=False,
)

started = time.perf_counter()
workflow = analyze_start_options(options, ExternalOpenCVBackend(ROOT))
geometry = workflow.analysis.geometry
proposals = geometry.metadata.get("primitive_proposals", [])
holes = [
    proposal
    for proposal in proposals
    if proposal.get("kind") == "inner_circle"
]
polygons = [
    proposal
    for proposal in proposals
    if proposal.get("kind") == "outer_regular_polygon"
]

report = {
    "elapsed_seconds": time.perf_counter() - started,
    "inner_loop_count": len(geometry.inner_loops),
    "circle_count": len(geometry.circles),
    "circles": [
        {
            "center": [circle.center.x_mm, circle.center.y_mm],
            "diameter_mm": 2.0 * circle.radius_mm,
        }
        for circle in geometry.circles
    ],
    "recommended_holes": [
        {
            "diameter_mm": 2.0 * proposal["radius"],
            "source": proposal.get("source"),
            "rank": proposal.get("rank"),
        }
        for proposal in holes
        if proposal.get("recommended")
    ],
    "polygon_proposals": [
        {
            "sides": proposal.get("sides"),
            "across_flats_mm": proposal.get("across_flats_mm"),
            "rms_error_mm": proposal.get("rms_error_mm"),
        }
        for proposal in polygons
    ],
    "proposal_summary": [
        proposal
        for proposal in proposals
    ],
}

output = ROOT / "build" / "roi-production" / "nut-final-ui.json"
output.write_text(json.dumps(report, indent=2), encoding="utf-8")
print(json.dumps(report))
