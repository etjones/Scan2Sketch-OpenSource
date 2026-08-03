"""Combine two 180-degree graph-paper scans into one scanner-fixed profile."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import statistics
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scan2sketch.core.distortion_calibration import (
    DistortionMap,
    DistortionSample,
)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--first", required=True)
    parser.add_argument("--second", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    first = json.loads(Path(args.first).read_text(encoding="utf-8"))
    second = json.loads(Path(args.second).read_text(encoding="utf-8"))
    first_map = DistortionMap.from_dict(first["distortion_map"])
    second_map = DistortionMap.from_dict(second["distortion_map"])
    if (
        first_map.reference_width_px != second_map.reference_width_px
        or first_map.reference_height_px != second_map.reference_height_px
    ):
        raise ValueError("Calibration scans have different pixel dimensions.")
    second_x = [item.x_px for item in second_map.samples]
    second_y = [item.y_px for item in second_map.samples]
    combined = []
    differences = []
    for sample in first_map.samples:
        if not (
            min(second_x) <= sample.x_px <= max(second_x)
            and min(second_y) <= sample.y_px <= max(second_y)
        ):
            continue
        second_x_mm, second_y_mm = second_map.correction_at(
            sample.x_px, sample.y_px
        )
        differences.append(math.hypot(
            sample.correction_x_mm - second_x_mm,
            sample.correction_y_mm - second_y_mm,
        ))
        combined.append(DistortionSample(
            sample.x_px,
            sample.y_px,
            0.5 * (sample.correction_x_mm + second_x_mm),
            0.5 * (sample.correction_y_mm + second_y_mm),
        ))
    if len(combined) < 100:
        raise ValueError("Calibration scans do not overlap sufficiently.")
    repeatability_rms = math.sqrt(
        sum(value * value for value in differences) / len(differences)
    )
    repeatability_standard = repeatability_rms * 0.5
    combined_map = DistortionMap(
        tuple(combined),
        first_map.reference_width_px,
        first_map.reference_height_px,
        repeatability_standard,
    )
    mm_per_pixel = statistics.mean(
        [float(first["mm_per_pixel"]), float(second["mm_per_pixel"])]
    )
    sorted_differences = sorted(differences)
    p95 = sorted_differences[
        min(len(sorted_differences) - 1, round(0.95 * (len(sorted_differences) - 1)))
    ]
    profile = {
        "schema_version": 1,
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "accepted": repeatability_standard <= 0.08,
        "reason": (
            "accepted" if repeatability_standard <= 0.08
            else "double-scan-repeatability-too-low"
        ),
        "quality": (
            "high" if repeatability_standard <= 0.05
            else "medium" if repeatability_standard <= 0.08
            else "review"
        ),
        "source_profiles": [str(args.first), str(args.second)],
        "source_image_sha256": [
            first.get("source_sha256") or first.get("source_image_sha256"),
            second.get("source_sha256") or second.get("source_image_sha256"),
        ],
        "source_image_size_px": [
            first_map.reference_width_px, first_map.reference_height_px
        ],
        "mm_per_pixel": mm_per_pixel,
        "effective_dpi": 25.4 / mm_per_pixel,
        "distortion_rms_mm": repeatability_standard,
        "double_scan_repeatability_rms_mm": repeatability_rms,
        "double_scan_repeatability_p95_mm": p95,
        "double_scan_overlap_points": len(combined),
        "distortion_map": combined_map.to_dict(),
    }
    target = Path(args.output)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(profile, indent=2), encoding="utf-8")
    print(json.dumps({key: value for key, value in profile.items()
                      if key != "distortion_map"}))
    return 0 if profile["accepted"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
