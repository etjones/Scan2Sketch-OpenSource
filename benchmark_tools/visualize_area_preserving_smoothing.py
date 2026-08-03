"""Render before/after overlays for bounded area-preserving contour smoothing."""

from __future__ import annotations

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import cv2
import numpy as np

from scan2sketch.core.correction_session import CorrectionSession
from scan2sketch.core.models import scan_geometry_from_dict


def pixels(loop, height, mm_per_pixel):
    return np.asarray([
        [
            round(point.x_mm / mm_per_pixel),
            round(height - 1 - point.y_mm / mm_per_pixel),
        ]
        for point in loop.normalized_points()
    ], dtype="int32")


def perimeter(points):
    return sum(
        ((end.x_mm - start.x_mm) ** 2 + (end.y_mm - start.y_mm) ** 2) ** 0.5
        for start, end in zip(points, points[1:] + points[:1])
    )


def roughness(points):
    values = []
    for index, point in enumerate(points):
        previous, following = points[index - 1], points[(index + 1) % len(points)]
        values.append(
            (
                (previous.x_mm - 2 * point.x_mm + following.x_mm) ** 2
                + (previous.y_mm - 2 * point.y_mm + following.y_mm) ** 2
            ) ** 0.5
        )
    return sum(values) / len(values)


def main():
    source = ROOT / "build" / "real-1200-baseline" / "wrench_geometry.json"
    image_path = ROOT / "build" / "real-1200-roi" / "wrench.png"
    output = ROOT / "build" / "smoothing-review"
    output.mkdir(parents=True, exist_ok=True)
    geometry = scan_geometry_from_dict(json.loads(source.read_text(encoding="utf-8")))
    session = CorrectionSession(geometry)
    details = session.smooth_outer_loop(
        0, maximum_displacement_mm=0.25, strength=0.35, iterations=3
    )
    smoothed = session.geometry
    image = cv2.imread(str(image_path), cv2.IMREAD_COLOR)
    if image is None:
        raise RuntimeError(image_path)
    before = pixels(geometry.outer_loops[0], image.shape[0], geometry.mm_per_pixel)
    after = pixels(smoothed.outer_loops[0], image.shape[0], geometry.mm_per_pixel)
    cv2.polylines(image, [before], True, (0, 0, 255), 3, cv2.LINE_AA)
    cv2.polylines(image, [after], True, (0, 255, 0), 2, cv2.LINE_AA)
    cv2.imwrite(str(output / "wrench_before_red_after_green.png"), image)
    before_points = geometry.outer_loops[0].normalized_points()
    after_points = smoothed.outer_loops[0].normalized_points()
    details.update({
        "perimeter_before_mm": perimeter(before_points),
        "perimeter_after_mm": perimeter(after_points),
        "roughness_before": roughness(before_points),
        "roughness_after": roughness(after_points),
    })
    (output / "report.json").write_text(
        json.dumps(details, indent=2), encoding="utf-8"
    )
    print(json.dumps(details))


if __name__ == "__main__":
    main()
