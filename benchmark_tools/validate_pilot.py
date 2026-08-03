"""Validate completeness, hashes, raster semantics and topology of the pilot."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import cv2
import numpy as np


ROOT = Path(__file__).resolve().parents[1]
DATASET = ROOT / "build" / "benchmark-pilot"
REQUIRED = (
    "clean_rgba.png", "clean_rgb.png", "ideal_binary_mask.png",
    "ideal_coverage_16bit.png", "scanner_clean.png", "scanner_shadow.png",
    "scanner_reflection.png", "scanner_blur.png", "scanner_dust.png",
    "render_metadata.json",
)


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def topology(mask):
    components = cv2.connectedComponents((mask > 0).astype("uint8"))[0] - 1
    contours, hierarchy = cv2.findContours(mask, cv2.RETR_TREE, cv2.CHAIN_APPROX_NONE)
    holes = 0
    if hierarchy is not None:
        for index in range(len(contours)):
            depth, parent = 0, int(hierarchy[0][index][3])
            while parent >= 0:
                depth += 1
                parent = int(hierarchy[0][parent][3])
            holes += depth % 2
    return components, holes


def main():
    manifest = json.loads((DATASET / "manifest.json").read_text(encoding="utf-8"))
    errors = []
    checked_views = 0
    for part in manifest["parts"]:
        part_dir = DATASET / "parts" / part["part_id"]
        reference = json.loads((part_dir / "reference_contour.json").read_text(encoding="utf-8"))
        if sha256(part_dir / "source.step") != reference["source_sha256"]:
            errors.append(f"{part['part_id']}: STEP hash mismatch")
        for view in part["views"]:
            view_dir = part_dir / "views" / view["view"]
            missing = [name for name in REQUIRED if not (view_dir / name).is_file()]
            if missing:
                errors.append(f"{part['part_id']}/{view['view']}: missing {missing}")
                continue
            metadata = json.loads((view_dir / "render_metadata.json").read_text(encoding="utf-8"))
            binary = cv2.imread(str(view_dir / "ideal_binary_mask.png"), cv2.IMREAD_UNCHANGED)
            coverage = cv2.imread(str(view_dir / "ideal_coverage_16bit.png"), cv2.IMREAD_UNCHANGED)
            if set(np.unique(binary)) - {0, 255}:
                errors.append(f"{part['part_id']}/{view['view']}: mask is not binary")
            if coverage.dtype != np.uint16:
                errors.append(f"{part['part_id']}/{view['view']}: coverage is not 16-bit")
            if binary.shape != (metadata["height_px"], metadata["width_px"]):
                errors.append(f"{part['part_id']}/{view['view']}: dimension mismatch")
            components, holes = topology(binary)
            expected = reference["expected_topology"]
            # Features below half a pixel may disappear in the hard mask; the
            # coverage and vector references remain authoritative for those.
            if components != expected["components"]:
                errors.append(f"{part['part_id']}/{view['view']}: component mismatch")
            if holes > expected["holes"]:
                errors.append(f"{part['part_id']}/{view['view']}: unexpected holes")
            checked_views += 1
    report = {
        "valid": not errors, "checked_parts": len(manifest["parts"]),
        "checked_views": checked_views, "errors": errors,
    }
    (DATASET / "validation_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if not errors else 1)


if __name__ == "__main__":
    main()
