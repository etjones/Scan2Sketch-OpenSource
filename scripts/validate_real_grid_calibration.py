"""One-command validation for the user's real graph-paper scan."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import cv2
import numpy as np

from scan2sketch.core.grid_calibration import (
    detect_millimetre_grid,
    distortion_map_from_grid,
)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--image", required=True)
    parser.add_argument("--dpi", type=float, default=1200.0)
    parser.add_argument(
        "--output", default=str(ROOT / "build" / "real-grid-calibration")
    )
    args = parser.parse_args()
    image_path = Path(args.image)
    output = Path(args.output)
    output.mkdir(parents=True, exist_ok=True)
    image = cv2.imread(str(image_path), cv2.IMREAD_COLOR)
    if image is None:
        raise ValueError(f"Image could not be loaded: {image_path}")
    detection = detect_millimetre_grid(
        cv2, np, image, expected_dpi=args.dpi
    )
    report = {
        "schema_version": 1,
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "source_image": str(image_path),
        "source_sha256": hashlib.sha256(image_path.read_bytes()).hexdigest(),
        "source_size_px": [image.shape[1], image.shape[0]],
        "requested_dpi": args.dpi,
        "accepted": detection.accepted,
        "reason": detection.reason,
        "estimated_tilt_deg": detection.estimated_tilt_deg,
        "vertical_line_count": len(detection.vertical_lines_px),
        "horizontal_line_count": len(detection.horizontal_lines_px),
        "spacing_rms_x_px": detection.spacing_rms_x_px,
        "spacing_rms_y_px": detection.spacing_rms_y_px,
    }
    scale = min(1.0, 1800.0 / max(image.shape[:2]))
    preview = (
        cv2.resize(
            image, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA
        )
        if scale < 1.0 else image.copy()
    )
    for x_px in detection.vertical_lines_px:
        cv2.line(preview, (round(x_px * scale), 0),
                 (round(x_px * scale), preview.shape[0] - 1),
                 (40, 210, 70), 1)
    for y_px in detection.horizontal_lines_px:
        cv2.line(preview, (0, round(y_px * scale)),
                 (preview.shape[1] - 1, round(y_px * scale)),
                 (255, 170, 20), 1)
    cv2.imwrite(str(output / "grid_preview.png"), preview)
    if detection.accepted:
        distortion, mm_per_pixel = distortion_map_from_grid(
            detection,
            image_size_px=(image.shape[1], image.shape[0]),
        )
        report.update({
            "effective_dpi": 25.4 / mm_per_pixel,
            "mm_per_pixel": mm_per_pixel,
            "distortion_rms_mm": distortion.rms_residual_mm,
            "control_point_count": len(distortion.samples),
        })
        profile = {
            **report,
            "quality": (
                "high" if distortion.rms_residual_mm <= 0.05
                else "medium" if distortion.rms_residual_mm <= 0.12
                else "review"
            ),
            "distortion_map": distortion.to_dict(),
        }
        (output / "scanner_calibration.json").write_text(
            json.dumps(profile, indent=2), encoding="utf-8"
        )
    (output / "calibration_report.json").write_text(
        json.dumps(report, indent=2), encoding="utf-8"
    )
    print(json.dumps(report))
    return 0 if detection.accepted else 2


if __name__ == "__main__":
    raise SystemExit(main())
