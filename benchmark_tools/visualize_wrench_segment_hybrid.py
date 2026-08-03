"""Visualize selected real-wrench hybrid sections with stable colors."""

from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import cv2
import numpy as np

from scan2sketch.core.models import scan_geometry_from_dict
from scan2sketch.core.segment_hybrid import (
    build_segment_hybrid_plan,
    select_segment_candidate,
)


COLORS = (
    (35, 196, 255), (210, 220, 0), (155, 92, 255), (255, 110, 145),
    (75, 220, 110), (55, 135, 255), (255, 155, 70), (210, 90, 210),
)


source = ROOT / "build" / "real-1200-baseline" / "wrench_geometry.json"
image_path = ROOT / "build" / "real-1200-roi" / "wrench.png"
output = ROOT / "build" / "segment-hybrid"
output.mkdir(parents=True, exist_ok=True)
geometry = scan_geometry_from_dict(json.loads(source.read_text(encoding="utf-8")))
plan = build_segment_hybrid_plan(geometry.outer_loops[0])
for section in plan["sections"]:
    by_kind = {item["kind"]: item for item in section["candidates"]}
    selected = by_kind.get("line") or by_kind.get("spline") or by_kind["source"]
    plan = select_segment_candidate(plan, section["id"], selected["id"])

image = cv2.imread(str(image_path), cv2.IMREAD_COLOR)
height = image.shape[0]
scale = geometry.mm_per_pixel
original = np.asarray([
    [round(point.x_mm / scale), round(height - 1 - point.y_mm / scale)]
    for point in geometry.outer_loops[0].normalized_points()
], dtype="int32")
cv2.polylines(image, [original], True, (40, 40, 220), 2, cv2.LINE_AA)
for index, section in enumerate(plan["sections"]):
    selected = next(
        item for item in section["candidates"]
        if item["id"] == section["selected_candidate_id"]
    )
    points = np.asarray([
        [round(x_mm / scale), round(height - 1 - y_mm / scale)]
        for x_mm, y_mm in selected["points_mm"]
    ], dtype="int32")
    cv2.polylines(image, [points], False, COLORS[index % len(COLORS)], 4, cv2.LINE_AA)
    midpoint = points[len(points) // 2]
    cv2.putText(
        image, str(index + 1), tuple(midpoint), cv2.FONT_HERSHEY_SIMPLEX,
        1.0, COLORS[index % len(COLORS)], 3, cv2.LINE_AA,
    )
cv2.imwrite(str(output / "wrench-segment-hybrid-overlay.png"), image)
print(output / "wrench-segment-hybrid-overlay.png")
