"""Validate real local edge-band analysis on the 1200-dpi wrench scan."""

from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scan2sketch.core.external_backend import ExternalOpenCVBackend
from scan2sketch.core.models import scan_geometry_from_dict
from scan2sketch.core.segment_hybrid import build_segment_hybrid_plan
from scan2sketch.core.correction_session import CorrectionSession


geometry = scan_geometry_from_dict(json.loads(
    (ROOT / "build" / "roi-production" / "wrench-geometry.json").read_text(
        encoding="utf-8"
    )
))
plan = build_segment_hybrid_plan(geometry.outer_loops[0])
section = max(plan["sections"], key=lambda item: item.get("length_mm", 0.0))
source = next(
    item for item in section["candidates"] if item["kind"] == "source"
)
image_path = next((Path.home() / "Downloads").glob("maul*1200dpi.png"))
result = ExternalOpenCVBackend(ROOT).analyze_local_segment(
    image_path,
    source["points_mm"],
    geometry.mm_per_pixel,
    "maximum",
)
guided_result = ExternalOpenCVBackend(ROOT).analyze_local_segment(
    image_path,
    source["points_mm"],
    geometry.mm_per_pixel,
    "precise",
    guide_points_mm=source["points_mm"],
)
assert guided_result["candidates"]
assert all(candidate.get("guided_by_user") for candidate in guided_result["candidates"])
assert result["candidates"]
assert all(
    candidate["uncertainty_mm"] > 0
    for candidate in result["candidates"]
)
session = CorrectionSession(geometry)
session.start_segment_hybrid()
updated_section = session.add_external_segment_candidates(
    section["id"], result["candidates"], "maximum"
)
best = min(
    (
        candidate for candidate in updated_section["candidates"]
        if candidate["kind"] == "image_edge"
    ),
    key=lambda candidate: candidate["uncertainty_mm"],
)
session.select_segment_hybrid_candidate(section["id"], best["id"])
applied = session.apply_segment_hybrid()
assert session.validate().valid
report = {
    "section_id": section["id"],
    "section_length_mm": section["length_mm"],
    "source_point_count": len(source["points_mm"]),
    "candidate_count": len(result["candidates"]),
    "guided_candidate_count": len(guided_result["candidates"]),
    "guided_search_verified": True,
    "best_candidate_id": best["id"],
    "assembled_provenance_count": len(applied["provenance"]),
    "topology_valid_after_apply": True,
    "candidates": [
        {
            "maximum_displacement_mm": item["maximum_displacement_mm"],
            "uncertainty_mm": item["uncertainty_mm"],
            "edge_strength": item["edge_strength"],
        }
        for item in result["candidates"]
    ],
}
output = ROOT / "build" / "roi-production" / "wrench-local-segment-report.json"
output.write_text(json.dumps(report, indent=2), encoding="utf-8")
print(json.dumps(report))
